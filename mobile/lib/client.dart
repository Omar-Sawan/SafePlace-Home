import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'dart:math';

import 'package:flutter/foundation.dart';
import 'package:shared_preferences/shared_preferences.dart';

typedef Json = Map<String, dynamic>;

class Reading {
  final Json raw;
  Reading(this.raw);
  double? number(String key) {
    final v = raw[key];
    return v is num && v.isFinite ? v.toDouble() : null;
  }

  bool? flag(String key) => raw[key] is bool ? raw[key] as bool : null;
  String get timestamp => raw['timestamp'] as String? ?? '';
  bool get tiltValid =>
      flag('tilt_valid') == true &&
      (raw['alarms'] as Json?)?['suspected_earthquake'] != true;
  double? get tilt => tiltValid ? number('tilt_change_deg') : null;
  double? get gas => flag('gas_sensor_ok') == true ? number('gas_adc_v') : null;
}

class SafePlaceClient extends ChangeNotifier {
  final SharedPreferencesAsync preferences;
  final HttpClient http = HttpClient()
    ..connectionTimeout = const Duration(seconds: 5);
  WebSocket? socket;
  StreamSubscription<dynamic>? subscription;
  Timer? retry;
  bool connected = false;
  bool disposed = false;
  String address = '';
  String token = '';
  String error = '';
  Json snapshot = {};
  Set<String> seen = {};
  Future<void> Function(Json)? onHazard;

  SafePlaceClient({SharedPreferencesAsync? preferences})
    : preferences = preferences ?? SharedPreferencesAsync();

  Reading get reading =>
      Reading(Map<String, dynamic>.from(snapshot['telemetry'] ?? {}));
  Json get status => Map<String, dynamic>.from(snapshot['status'] ?? {});
  bool get stale =>
      !connected || status['stale'] != false || status['connected'] != true;
  List<Json> get events => (snapshot['events'] as List? ?? [])
      .map((v) => Map<String, dynamic>.from(v))
      .toList();
  List<Json> get history => (snapshot['history'] as List? ?? [])
      .map((v) => Map<String, dynamic>.from(v))
      .toList();

  Future<void> restore() async {
    address = await preferences.getString('address') ?? '';
    token = await preferences.getString('token') ?? '';
    seen = (await preferences.getStringList('seen') ?? []).toSet();
    final cached = await preferences.getString('cached');
    if (cached != null) {
      try {
        snapshot = jsonDecode(cached) as Json;
      } catch (_) {
        snapshot = {};
      }
    }
    notifyListeners();
    if (address.isNotEmpty && token.isNotEmpty) {
      await connect();
    }
  }

  static Uri validateAddress(String value) {
    final uri = Uri.parse(value.trim());
    if (!['http', 'https'].contains(uri.scheme) ||
        uri.host.isEmpty ||
        uri.userInfo.isNotEmpty ||
        (uri.path.isNotEmpty && uri.path != '/')) {
      throw const FormatException(
        'Enter a complete server address such as http://LAPTOP_IP:8000',
      );
    }
    return uri.replace(path: '', query: null, fragment: null);
  }

  Future<dynamic> request(
    String path, {
    Json? body,
    String method = 'GET',
    String? server,
  }) async {
    final deadline = Duration(
      seconds: (path == 'home/chat' || path == 'voice/transcribe') ? 150 : 6,
    );
    final uri = Uri.parse('${server ?? address}/api/$path');
    final req = await http.openUrl(method, uri).timeout(deadline);
    req.headers.set('Authorization', 'Bearer $token');
    if (body != null) {
      req.headers.contentType = ContentType.json;
      req.write(jsonEncode(body));
    }
    final response = await req.close().timeout(deadline);
    final text = await utf8.decoder.bind(response).join().timeout(deadline);
    if (response.statusCode >= 400) {
      if (path == 'voice/transcribe') {
        String detail = 'Voice recognition failed. Check your connection.';
        try {
          final value = jsonDecode(text);
          if (value is Map && value['detail'] is String) {
            detail = (value['detail'] as String).substring(
              0,
              (value['detail'] as String).length.clamp(0, 500),
            );
          }
        } catch (_) {}
        throw HttpException(detail);
      }
      throw HttpException(
        'Server returned ${response.statusCode}. Check the pairing code and connection.',
      );
    }
    return jsonDecode(text);
  }

  Future<void> pair(String server, String code) async {
    final previousAddress = address;
    final previousToken = token;
    address = validateAddress(server).toString();
    try {
      final result = await request(
        'pair',
        body: {'code': code},
        method: 'POST',
      );
      token = result['token'] as String;
    } catch (_) {
      address = previousAddress;
      token = previousToken;
      rethrow;
    }
    await preferences.setString('address', address);
    await preferences.setString('token', token);
    await connect();
  }

  Future<void> connect() async {
    retry?.cancel();
    await subscription?.cancel();
    await socket?.close();
    connected = false;
    notifyListeners();
    try {
      final uri = Uri.parse(address).replace(
        scheme: address.startsWith('https') ? 'wss' : 'ws',
        path: '/ws/live',
      );
      socket = await WebSocket.connect(uri.toString())
          .timeout(const Duration(seconds: 6));
      socket!.pingInterval = const Duration(seconds: 15);
      socket!.add(jsonEncode({'token': token}));
      subscription = socket!.listen(
        (raw) async {
          try {
            final data = jsonDecode(raw as String) as Json;
            if (data['api_version'] != '1.0') {
              return;
            }
            snapshot = data;
            connected = true;
            error = '';
            notifyListeners();
            await preferences.setString('cached', jsonEncode(data));
            for (final event in events.reversed) {
              final id =
                  '${event['source']}:${event['device_id']}:${event['event_id']}';
              if (seen.add(id) &&
                  event['state'] == 'start' &&
                  [
                    'gas_detected',
                    'suspected_earthquake',
                    'tilt_threshold_exceeded',
                  ].contains(event['type']) &&
                  DateTime.now()
                          .difference(
                            DateTime.parse(event['timestamp'] as String),
                          )
                          .inSeconds
                          .abs() <
                      15) {
                await onHazard?.call(event);
              }
            }
            if (seen.length > 1000) {
              seen = seen.toList().sublist(seen.length - 1000).toSet();
            }
            await preferences.setStringList('seen', seen.toList());
          } catch (_) {
            error = 'An update could not be read';
            notifyListeners();
          }
        },
        onError: (_) => lost(),
        onDone: lost,
        cancelOnError: true,
      );
    } catch (_) {
      lost();
    }
  }

  void lost() {
    if (disposed) {
      return;
    }
    connected = false;
    error = 'Disconnected. Cached data is stale. Reconnecting…';
    notifyListeners();
    retry?.cancel();
    retry = Timer(const Duration(seconds: 3), connect);
  }

  Future<void> acknowledge(Json event) async {
    final id = Uri.encodeComponent(event['event_id'] as String);
    final query = Uri(
      queryParameters: {
        'source': event['source'] as String,
        'device_id': event['device_id'] as String,
      },
    ).query;
    await request('events/$id/acknowledge?$query', body: {}, method: 'POST');
  }

  Future<void> requestHelp(Json event, String message) async {
    // Reuse the ID after a failed/lost HTTP response so retrying cannot duplicate it.
    final key =
        'help:${jsonEncode([address, event['source'], event['device_id'], event['event_id'], message])}';
    var id = await preferences.getString(key);
    id ??= List.generate(
      16,
      (_) => Random.secure().nextInt(256).toRadixString(16).padLeft(2, '0'),
    ).join();
    await preferences.setString(key, id);
    await request(
      'help-requests',
      method: 'POST',
      body: {
        'request_id': id,
        'source': event['source'],
        'device_id': event['device_id'],
        'event_id': event['event_id'],
        'message': message,
      },
    );
  }

  @override
  void dispose() {
    disposed = true;
    retry?.cancel();
    subscription?.cancel();
    socket?.close();
    http.close(force: true);
    super.dispose();
  }
}
