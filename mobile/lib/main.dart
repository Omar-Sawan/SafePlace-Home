import 'dart:async';
import 'dart:convert';
import 'dart:math' as math;

import 'package:material_ui/material_ui.dart';
import 'package:flutter_local_notifications/flutter_local_notifications.dart';
import 'package:flutter/services.dart';

import 'client.dart';
import 'home_assistant.dart';
import 'charts.dart';

void main() {
  WidgetsFlutterBinding.ensureInitialized();
  runApp(const SafePlaceApp());
}

String showValue(dynamic value, [String unit = '']) =>
    value is num && value.isFinite
    ? '${value.toStringAsFixed(3)} $unit'.trim()
    : 'Unavailable';
String readable(String value) => value.replaceAll('_', ' ');
String localTime(dynamic value) {
  final stamp = DateTime.tryParse(value?.toString() ?? '');
  return stamp?.toLocal().toString().split('.').first ?? 'Unavailable';
}

class SafePlaceApp extends StatefulWidget {
  const SafePlaceApp({super.key});
  @override
  State<SafePlaceApp> createState() => _SafePlaceAppState();
}

class _SafePlaceAppState extends State<SafePlaceApp> {
  final client = SafePlaceClient();
  final notices = FlutterLocalNotificationsPlugin();
  bool ready = false,
      light = false,
      sound = true,
      vibrate = true,
      notifications = false;
  String notificationError = '';
  static const monitor = MethodChannel('safeplace/monitor');
  Timer? statusTimer;
  String configured = '';

  Future<void> monitorCommand(String command) async {
    try {
      await monitor.invokeMethod(command);
      if (command == 'stop') notifications = false;
      await refreshMonitor();
    } catch (_) {
      if (mounted) {
        setState(
          () => notificationError =
              'Monitoring unavailable. Check Android permissions.',
        );
      }
    }
  }

  Future<void> refreshMonitor() async {
    try {
      final result = await monitor.invokeMapMethod<String, dynamic>('status');
      if (!mounted) return;
      setState(() {
        notifications = result?['enabled'] == true;
        notificationError = notifications
            ? (result?['status']?.toString() ?? 'Connecting')
            : 'Background monitoring is off';
      });
    } on PlatformException {
      /* Device status will be checked again. */
    } on MissingPluginException {
      /* Desktop widget tests have no Android host. */
    }
  }

  Future<void> configureMonitor() async {
    if (client.address.isEmpty || client.token.isEmpty) return;
    await monitor.invokeMethod('configure', {
      'address': client.address,
      'token': client.token,
      'sound': sound,
      'vibrate': vibrate,
    });
    configured = '${client.address}|${client.token}|$sound|$vibrate';
    notifications = true;
  }

  void syncMonitor() {
    final current = '${client.address}|${client.token}|$sound|$vibrate';
    if (notifications && configured != current) {
      configured = current;
      unawaited(
        configureMonitor().catchError((Object _) {
          if (mounted) {
            setState(
              () =>
                  notificationError = 'Reopen monitoring settings to reconnect',
            );
          }
        }),
      );
    }
  }

  @override
  void initState() {
    super.initState();
    unawaited(initialize());
  }

  Future<void> initialize() async {
    light = await client.preferences.getBool('light') ?? false;
    sound = await client.preferences.getBool('sound') ?? true;
    vibrate = await client.preferences.getBool('vibrate') ?? true;
    await client.restore();
    await refreshMonitor();
    if (notifications) {
      try {
        await configureMonitor();
      } catch (_) {
        notifications = false;
      }
    }
    client.addListener(syncMonitor);
    statusTimer = Timer.periodic(
      const Duration(seconds: 5),
      (_) => refreshMonitor(),
    );
    if (mounted) {
      setState(() => ready = true);
    }
  }

  Future<void> enableNotifications() async {
    try {
      await notices.initialize(
        settings: const InitializationSettings(
          android: AndroidInitializationSettings('notification_icon'),
        ),
      );
      final android = await notices
          .resolvePlatformSpecificImplementation<
            AndroidFlutterLocalNotificationsPlugin
          >()
          ?.requestNotificationsPermission();
      if (android == true) {
        await configureMonitor();
        await refreshMonitor();
      } else if (mounted) {
        setState(
          () => notificationError = 'Notification permission was declined. Enable it in Android app settings.',
        );
      }
    } catch (_) {
      if (mounted) {
        setState(
          () => notificationError = 'Notifications unavailable on this device',
        );
      }
    }
  }

  @override
  void dispose() {
    statusTimer?.cancel();
    client.removeListener(syncMonitor);
    client.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => MaterialApp(
    title: 'SafePlace',
    debugShowCheckedModeBanner: false,
    theme: ThemeData(
      brightness: Brightness.light,
      colorSchemeSeed: const Color(0xff268c71),
      useMaterial3: true,
    ),
    darkTheme: ThemeData(
      brightness: Brightness.dark,
      colorSchemeSeed: const Color(0xff61dfb2),
      scaffoldBackgroundColor: const Color(0xff0b1019),
      useMaterial3: true,
    ),
    themeMode: light ? ThemeMode.light : ThemeMode.dark,
    home: !ready
        ? const Scaffold(
            body: Center(
              child: Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  Icon(Icons.shield_outlined, size: 64),
                  SizedBox(height: 16),
                  Text('SafePlace'),
                  CircularProgressIndicator(),
                ],
              ),
            ),
          )
        : AnimatedBuilder(
            animation: client,
            builder: (context, _) =>
                client.address.isEmpty || client.token.isEmpty
                ? ConnectionScreen(client: client)
                : Home(
                    client: client,
                    light: light,
                    sound: sound,
                    vibrate: vibrate,
                    notificationStatus: notificationError,
                    onNotifications: enableNotifications,
                    onStopMonitoring: () => monitorCommand('stop'),
                    onTestNotification: () => monitorCommand('test'),
                    onAndroidSettings: () => monitorCommand('settings'),
                    onBatterySettings: () => monitorCommand('battery'),
                    onSettings: (key, value) async {
                      await client.preferences.setBool(key, value);
                      setState(() {
                        if (key == 'light') {
                          light = value;
                        }
                        if (key == 'sound') {
                          sound = value;
                        }
                        if (key == 'vibrate') {
                          vibrate = value;
                        }
                      });
                      syncMonitor();
                    },
                  ),
          ),
  );
}

class ConnectionScreen extends StatefulWidget {
  final SafePlaceClient client;
  const ConnectionScreen({super.key, required this.client});
  @override
  State<ConnectionScreen> createState() => _ConnectionScreenState();
}

class _ConnectionScreenState extends State<ConnectionScreen> {
  final address = TextEditingController();
  final code = TextEditingController();
  bool busy = false;
  String message = '';
  @override
  void initState() {
    super.initState();
    address.text = widget.client.address;
  }

  @override
  void dispose() {
    address.dispose();
    code.dispose();
    super.dispose();
  }

  Future<void> connect() async {
    setState(() => busy = true);
    try {
      await widget.client.pair(address.text.trim(), code.text.trim());
      if (mounted && Navigator.of(context).canPop()) {
        Navigator.of(context).pop();
      }
    } catch (e) {
      if (mounted) {
        setState(() => message = e.toString());
      }
    } finally {
      if (mounted) {
        setState(() => busy = false);
      }
    }
  }

  Future<void> test() async {
    try {
      SafePlaceClient.validateAddress(address.text);
      final health = await widget.client.request(
        'health',
        server: address.text.trim().replaceAll(RegExp(r'/$'), ''),
      );
      if (mounted) {
        setState(
          () => message = health['ok'] == true
              ? 'Server is reachable'
              : 'Unexpected server response',
        );
      }
    } catch (e) {
      if (mounted) {
        setState(() => message = e.toString());
      }
    }
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: const Text('Local connection')),
    body: ListView(
      padding: const EdgeInsets.all(24),
      children: [
        const Icon(Icons.shield_outlined, size: 60, color: Color(0xff61dfb2)),
        const SizedBox(height: 24),
        Text(
          'Connect to SafePlace',
          style: Theme.of(context).textTheme.headlineSmall,
        ),
        const SizedBox(height: 12),
        const Text(
          'Connect your phone and laptop to the same Wi-Fi. Use the LAN URL and pairing code from the laptop server terminal.',
        ),
        const SizedBox(height: 24),
        TextField(
          controller: address,
          keyboardType: TextInputType.url,
          decoration: const InputDecoration(
            labelText: 'Laptop server URL',
            hintText: 'http://LAPTOP_IP:8000',
            border: OutlineInputBorder(),
          ),
        ),
        const SizedBox(height: 18),
        TextField(
          controller: code,
          decoration: const InputDecoration(
            labelText: 'Pairing code',
            border: OutlineInputBorder(),
          ),
        ),
        const SizedBox(height: 18),
        FilledButton(
          onPressed: busy ? null : connect,
          child: Text(busy ? 'Connecting…' : 'Pair and connect'),
        ),
        OutlinedButton(
          onPressed: busy ? null : test,
          child: const Text('Test server connection'),
        ),
        if (message.isNotEmpty)
          Padding(
            padding: const EdgeInsets.only(top: 16),
            child: Text(message),
          ),
      ],
    ),
  );
}

class Home extends StatefulWidget {
  final SafePlaceClient client;
  final bool light, sound, vibrate;
  final String notificationStatus;
  final VoidCallback onNotifications;
  final VoidCallback? onStopMonitoring,
      onTestNotification,
      onAndroidSettings,
      onBatterySettings;
  final Future<void> Function(String, bool) onSettings;
  const Home({
    super.key,
    required this.client,
    required this.light,
    required this.sound,
    required this.vibrate,
    required this.notificationStatus,
    required this.onNotifications,
    this.onStopMonitoring,
    this.onTestNotification,
    this.onAndroidSettings,
    this.onBatterySettings,
    required this.onSettings,
  });
  @override
  State<Home> createState() => _HomeState();
}

class _HomeState extends State<Home> {
  int tab = 0;
  String monitor = 'Gas';
  String query = '';
  String eventState = 'all';
  List<Json> historical = [];
  Json historicalStats = {};
  int seconds = 300;
  String? historyStart, historyEnd;
  String historyError = '';
  String settingsError = '';
  Json? serverSettings;
  Json? sim;
  String scenario = 'normal';
  SafePlaceClient get c => widget.client;
  Reading get r => c.reading;
  Json get analysis => Map<String, dynamic>.from(c.snapshot['analysis'] ?? {});
  Json forecast(String key) => Map<String, dynamic>.from(
    analysis[key] ?? {'available': false, 'reason': 'Insufficient data'},
  );
  Widget box(String title, Widget child) => Card(
    child: Padding(
      padding: const EdgeInsets.all(18),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(title, style: Theme.of(context).textTheme.titleMedium),
          const SizedBox(height: 12),
          child,
        ],
      ),
    ),
  );
  Widget metric(String title, dynamic v, String unit) => box(
    title,
    Text(showValue(v, unit), style: Theme.of(context).textTheme.headlineMedium),
  );
  Widget fields(Json fields) => Column(
    children: fields.entries
        .map(
          (entry) => Padding(
            padding: const EdgeInsets.symmetric(vertical: 7),
            child: Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Expanded(child: Text(readable(entry.key))),
                const SizedBox(width: 12),
                Expanded(
                  child: Text(
                    entry.value?.toString() ?? 'Unavailable',
                    textAlign: TextAlign.right,
                  ),
                ),
              ],
            ),
          ),
        )
        .toList(),
  );
  Widget projection(String name, String key, String unit) {
    final f = forecast(key);
    return box(
      '$name forecast',
      Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            !c.stale && f['available'] == true
                ? showValue(f['projected'], unit)
                : 'Insufficient data or stale source',
            style: Theme.of(context).textTheme.titleLarge,
          ),
          if (f['available'] != true)
            Text(f['reason']?.toString() ?? 'Insufficient data'),
          fields({
            'current': showValue(f['current'], unit),
            'method': f['method'],
            'slope_per_minute': showValue(f['slope_per_minute'], unit),
            'samples': f['valid_samples'],
            'history_span_s': f['span_s'],
            'validation_mae': f['validation_mae'],
            'persistence_mae': f['persistence_mae'],
            'target': localTime(analysis['projection_target_at']),
            'horizon_s': analysis['horizon_s'],
          }),
        ],
      ),
    );
  }

  Widget chart(
    String title,
    List<String> keys,
    String unit, {
    String? forecastKey,
    List<Json>? rows,
  }) => SensorChart(
    title: title,
    unit: unit,
    rows: rows ?? c.history,
    keys: keys,
    forecast: forecastKey == null || c.stale ? null : forecast(forecastKey),
  );

  List<Widget> overview() {
    final a = Map<String, dynamic>.from(r.raw['alarms'] ?? {});
    return [
      box(
        'Monitoring status',
        fields({
          'status': c.stale ? 'Unavailable or stale' : c.status['overall'],
          'active_alarms': a.values.where((v) => v == true).length,
          'physical_outputs': r.raw['outputs_active'],
          'last_telemetry': localTime(r.timestamp),
          'telemetry_age_s': c.status['telemetry_age_s'],
        }),
      ),
      metric('Gas sensor response', r.gas, 'V'),
      metric('Vibration RMS', r.number('vibration_rms_g'), 'g'),
      metric('Structural tilt', r.tilt, '°'),
      chart(
        'Gas sensor response',
        ['gas_adc_v'],
        'V',
        forecastKey: 'gas_adc_v_forecast',
      ),
      chart('Vibration RMS', ['vibration_rms_g'], 'g'),
      projection('Gas', 'gas_adc_v_forecast', 'V'),
      projection('Tilt', 'tilt_change_deg_forecast', '°'),
    ];
  }

  List<Widget> monitorWidgets() {
    final a = r.raw['acceleration_g'] as Json? ?? {};
    return [
      SegmentedButton<String>(
        segments: const [
          ButtonSegment(
            value: 'Gas',
            label: Text('Gas'),
            icon: Icon(Icons.local_fire_department_outlined),
          ),
          ButtonSegment(
            value: 'Vibration',
            label: Text('Vibration'),
            icon: Icon(Icons.vibration),
          ),
          ButtonSegment(
            value: 'Tilt',
            label: Text('Tilt'),
            icon: Icon(Icons.apartment),
          ),
        ],
        selected: {monitor},
        onSelectionChanged: (value) => setState(() => monitor = value.first),
      ),
      const SizedBox(height: 14),
      if (monitor == 'Gas') ...[
        metric('MQ-5 sensor response', r.gas, 'V'),
        metric(
          'Clean-air response delta',
          r.number('gas_response_delta_v'),
          'V',
        ),
        box(
          'Gas sensor',
          fields({
            'gas_type': 'Unknown',
            'concentration': 'Unavailable',
            'gas_alarm': (r.raw['alarms'] as Json?)?['gas'],
            'sensor_ready': r.flag('gas_ready'),
            'conditioning': r.flag('mq5_conditioned'),
            'sensor_ok': r.flag('gas_sensor_ok'),
            'threshold_delta_v': r.number('gas_threshold_delta_v'),
            'last_measurement': localTime(r.timestamp),
          }),
        ),
        chart(
          'Measured response and forecast',
          ['gas_adc_v'],
          'V',
          forecastKey: 'gas_adc_v_forecast',
        ),
        projection('Gas', 'gas_adc_v_forecast', 'V'),
      ],
      if (monitor == 'Vibration') ...[
        box(
          'Acceleration',
          fields({
            'X_g': showValue(a['x']),
            'Y_g': showValue(a['y']),
            'Z_g': showValue(a['z']),
          }),
        ),
        metric('Vibration RMS', r.number('vibration_rms_g'), 'g'),
        metric('Vibration peak', r.number('vibration_peak_g'), 'g'),
        chart('Three-axis acceleration', ['x', 'y', 'z'], 'g'),
        chart('RMS activity', ['vibration_rms_g'], 'g'),
        chart('Peak activity', ['vibration_peak_g'], 'g'),
        box(
          'Recent vibration analysis',
          fields(
            Map<String, dynamic>.from(analysis['vibration_last_60s'] ?? {}),
          ),
        ),
        const Padding(
          padding: EdgeInsets.all(16),
          child: Text('The origin of shaking is unconfirmed.'),
        ),
      ],
      if (monitor == 'Tilt') ...[
        box(
          'Structural tilt',
          Column(
            children: [
              Transform.rotate(
                angle: c.stale ? 0 : (r.tilt ?? 0) * math.pi / 180,
                child: const Icon(
                  Icons.apartment,
                  size: 90,
                  color: Color(0xff8d9bff),
                ),
              ),
              Text(
                showValue(r.tilt, '°'),
                style: Theme.of(context).textTheme.headlineMedium,
              ),
              if (!r.tiltValid)
                const Text(
                  'Tilt temporarily unavailable. Motion or calibration makes estimation unreliable.',
                ),
            ],
          ),
        ),
        box(
          'Installation reference',
          fields({
            'calibration_valid': r.flag('calibration_valid'),
            'tilt_valid': r.tiltValid,
            'threshold_deg': r.number('tilt_threshold_deg'),
            'tilt_alarm': (r.raw['alarms'] as Json?)?['tilt'],
          }),
        ),
        chart(
          'Measured tilt and forecast',
          ['tilt_change_deg'],
          'degrees',
          forecastKey: 'tilt_change_deg_forecast',
        ),
        projection('Tilt', 'tilt_change_deg_forecast', '°'),
        const Padding(
          padding: EdgeInsets.all(16),
          child: Text(
            'Tilt monitoring provides structural movement warnings. Collapse cannot be determined from this sensor alone.',
          ),
        ),
      ],
      FilledButton.tonal(
        onPressed: () => Navigator.of(context).push(
          MaterialPageRoute(
            builder: (_) => Scaffold(
              appBar: AppBar(title: const Text('Forecasting')),
              body: ListView(
                padding: const EdgeInsets.all(16),
                children: [
                  projection('Gas', 'gas_adc_v_forecast', 'V'),
                  projection('Tilt', 'tilt_change_deg_forecast', '°'),
                ],
              ),
            ),
          ),
        ),
        child: const Text('Open forecasting'),
      ),
    ];
  }

  Future<void> loadHistory() async {
    try {
      final query = Uri(
        queryParameters: {
          'limit': '1000',
          'start':
              historyStart ??
              DateTime.now()
                  .toUtc()
                  .subtract(Duration(seconds: seconds))
                  .toIso8601String(),
          'end': ?historyEnd,
        },
      ).query;
      final result = await Future.wait([
        c.request('telemetry/history?$query'),
        c.request('statistics?$query'),
      ]);
      final rows = result[0] as List;
      if (mounted) {
        setState(() {
          historical = rows.reversed
              .map((v) => Map<String, dynamic>.from(v))
              .toList();
          historicalStats = result[1] is Map
              ? Map<String, dynamic>.from(result[1])
              : {};
        });
      }
    } catch (e) {
      if (mounted) {
        setState(() => historyError = e.toString());
      }
    }
  }

  Future<void> customRange() async {
    final dates = await showDateRangePicker(
      context: context,
      firstDate: DateTime(2020),
      lastDate: DateTime.now().add(const Duration(days: 1)),
    );
    if (dates == null) {
      return;
    }
    setState(() {
      historyStart = dates.start.toUtc().toIso8601String();
      historyEnd = dates.end
          .add(const Duration(days: 1))
          .toUtc()
          .toIso8601String();
    });
    await loadHistory();
  }

  List<Widget> historyWidgets() => [
    DropdownButtonFormField<int>(
      initialValue: seconds,
      decoration: const InputDecoration(labelText: 'History range'),
      items: const [
        DropdownMenuItem(value: 60, child: Text('Last minute')),
        DropdownMenuItem(value: 300, child: Text('Last 5 minutes')),
        DropdownMenuItem(value: 900, child: Text('Last 15 minutes')),
        DropdownMenuItem(value: 3600, child: Text('Last hour')),
        DropdownMenuItem(value: 86400, child: Text('Last 24 hours')),
      ],
      onChanged: (v) {
        setState(() {
          seconds = v!;
          historyStart = historyEnd = null;
        });
        unawaited(loadHistory());
      },
    ),
    Row(
      children: [
        Expanded(
          child: OutlinedButton(
            onPressed: loadHistory,
            child: const Text('Load history'),
          ),
        ),
        Expanded(
          child: OutlinedButton(
            onPressed: customRange,
            child: const Text('Custom dates'),
          ),
        ),
      ],
    ),
    if (historyError.isNotEmpty) Text(historyError),
    Text(
      '${historical.length} samples · latest 1,000 records in selected range',
    ),
    chart(
      'Gas history',
      ['gas_adc_v', 'gas_response_delta_v'],
      'V',
      rows: historical,
    ),
    chart(
      'Vibration history',
      ['vibration_rms_g', 'vibration_peak_g'],
      'g',
      rows: historical,
    ),
    chart('Tilt history', ['tilt_change_deg'], 'degrees', rows: historical),
    box(
      'Gas event analysis',
      fields({
        'number_of_events': historicalStats['gas_events']?['count'],
        'average_duration_s':
            historicalStats['gas_events']?['average_duration_s'],
        'ongoing_duration_s':
            historicalStats['gas_events']?['ongoing_duration_s'],
        'maximum_sensor_voltage': historicalStats['gas_adc_v']?['maximum'],
        'recurring_hours_utc':
            historicalStats['gas_events']?['recurring_hours_utc'] ??
            'Insufficient data',
      }),
    ),
    box(
      'Sensor availability',
      fields(Map<String, dynamic>.from(historicalStats['availability'] ?? {})),
    ),
  ];
  Future<void> requestHelp(Json event) async {
    final message = TextEditingController(
      text: 'Please check this incident. I need help.',
    );
    final accepted = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Request help from laptop operator'),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            const Text(
              'This sends a message to your SafePlace laptop server. It does not contact emergency services.',
            ),
            TextField(
              controller: message,
              maxLength: 500,
              decoration: const InputDecoration(labelText: 'Message'),
            ),
          ],
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(ctx, false),
            child: const Text('Cancel'),
          ),
          FilledButton(
            onPressed: () {
              if (message.text.trim().isNotEmpty) Navigator.pop(ctx, true);
            },
            child: const Text('Send request'),
          ),
        ],
      ),
    );
    final text = message.text.trim();
    // Dispose after the dialog's closing animation releases its text field.
    Future<void>.delayed(const Duration(seconds: 1), message.dispose);
    if (accepted != true) return;
    try {
      await c.requestHelp(event, text);
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(
            content: Text(
              'Help request logged by laptop. No emergency service contacted.',
            ),
          ),
        );
      }
    } catch (_) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(
            content: Text(
              'Delivery not confirmed. Check Wi-Fi and retry the same message.',
            ),
          ),
        );
      }
    }
  }

  List<Widget> eventWidgets() {
    final events = c.events
        .where(
          (event) =>
              jsonEncode(event).toLowerCase().contains(query.toLowerCase()) &&
              (eventState == 'all' || event['state'] == eventState),
        )
        .toList();
    return [
      TextField(
        decoration: const InputDecoration(
          labelText: 'Search events',
          prefixIcon: Icon(Icons.search),
        ),
        onChanged: (text) => setState(() => query = text),
      ),
      DropdownButton<String>(
        value: eventState,
        isExpanded: true,
        items: const [
          DropdownMenuItem(value: 'all', child: Text('All events')),
          DropdownMenuItem(value: 'start', child: Text('Start events')),
          DropdownMenuItem(value: 'clear', child: Text('Clear events')),
        ],
        onChanged: (v) => setState(() => eventState = v!),
      ),
      if (events.isEmpty)
        const Padding(
          padding: EdgeInsets.all(24),
          child: Text('No matching events'),
        ),
      for (final event in events)
        Card(
          child: ListTile(
            leading: Icon(
              event['state'] == 'start'
                  ? Icons.warning_amber
                  : Icons.check_circle_outline,
              color: event['state'] == 'start'
                  ? const Color(0xfff4c270)
                  : const Color(0xff61dfb2),
            ),
            title: Text(readable(event['type'] as String)),
            subtitle: Text(
              '${event['state']} · ${localTime(event['timestamp'])}\n${event['source']} · ${event['origin']}',
            ),
            isThreeLine: true,
            onTap: () => showDialog<void>(
              context: context,
              builder: (context) => AlertDialog(
                title: Text(readable(event['type'] as String)),
                content: SingleChildScrollView(child: fields(event)),
                actions: [
                  TextButton(
                    onPressed: () => Navigator.pop(context),
                    child: const Text('Close'),
                  ),
                  if ([
                        'gas_detected',
                        'suspected_earthquake',
                        'tilt_threshold_exceeded',
                      ].contains(event['type']) &&
                      ['start', 'started', 'active'].contains(event['state']))
                    TextButton(
                      onPressed: () {
                        Navigator.pop(context);
                        requestHelp(event);
                      },
                      child: const Text('Request help'),
                    ),
                  if (event['acknowledged'] != true)
                    TextButton(
                      onPressed: () async {
                        try {
                          await c.acknowledge(event);
                          if (context.mounted) {
                            Navigator.pop(context);
                          }
                        } catch (e) {
                          if (context.mounted) {
                            ScaffoldMessenger.of(context).showSnackBar(
                              SnackBar(content: Text(e.toString())),
                            );
                          }
                        }
                      },
                      child: const Text('Confirm alert'),
                    ),
                ],
              ),
            ),
          ),
        ),
      const Padding(
        padding: EdgeInsets.all(16),
        child: Text(
          'Acknowledgment records your review. Raspberry Pi alarm states remain authoritative.',
        ),
      ),
    ];
  }

  Future<void> loadSettings() async {
    try {
      final settings = await c.request('settings') as Json;
      final simulation = await c.request('simulation') as Json;
      if (mounted) {
        setState(() {
          serverSettings = settings;
          sim = simulation;
          scenario = simulation['scenario'] as String;
        });
      }
    } catch (e) {
      if (mounted) {
        setState(() => settingsError = e.toString());
      }
    }
  }

  Future<void> control(String action) async {
    try {
      final result = await c.request(
        'simulation',
        body: {'scenario': scenario, 'action': action},
        method: 'POST',
      );
      if (mounted) {
        setState(() {
          sim = Map<String, dynamic>.from(result);
          scenario = sim!['scenario'] as String;
        });
      }
    } catch (e) {
      if (mounted) {
        setState(() => settingsError = e.toString());
      }
    }
  }

  List<Widget> settingsWidgets() => [
    box(
      'Appearance and notifications',
      Column(
        children: [
          SwitchListTile(
            title: const Text('Light theme'),
            value: widget.light,
            onChanged: (v) => widget.onSettings('light', v),
          ),
          SwitchListTile(
            title: const Text('Notification sound'),
            value: widget.sound,
            onChanged: (v) => widget.onSettings('sound', v),
          ),
          SwitchListTile(
            title: const Text('Notification vibration'),
            value: widget.vibrate,
            onChanged: (v) => widget.onSettings('vibrate', v),
          ),
          FilledButton.tonal(
            onPressed: widget.onNotifications,
            child: const Text('Start background monitoring'),
          ),
          Wrap(
            spacing: 8,
            children: [
              TextButton(
                onPressed: widget.onStopMonitoring,
                child: const Text('Stop monitoring'),
              ),
              TextButton(
                onPressed: widget.onTestNotification,
                child: const Text('Test sound'),
              ),
              TextButton(
                onPressed: widget.onAndroidSettings,
                child: const Text('Android app settings'),
              ),
            ],
          ),
          TextButton(
            onPressed: widget.onBatterySettings,
            child: const Text('Battery optimization settings'),
          ),
          if (widget.notificationStatus.isNotEmpty)
            Text(widget.notificationStatus),
          const SizedBox(height: 12),
          const Text(
            'While monitoring is on, SafePlace checks the laptop over Wi-Fi with a persistent Android notification. Unconfirmed alerts repeat every 60 seconds, including while locked. Allow notifications, sound and lock-screen visibility in Android settings. In Battery optimization settings, select All apps > SafePlace > Don\'t optimize if available. Battery restrictions, Do Not Disturb, force-stop or lost Wi-Fi can prevent delivery. Reopen after a phone restart.',
          ),
        ],
      ),
    ),
    box(
      'Connection',
      Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(c.address),
          const SizedBox(height: 12),
          OutlinedButton(
            onPressed: () => Navigator.of(context).push(
              MaterialPageRoute(builder: (_) => ConnectionScreen(client: c)),
            ),
            child: const Text('Change local server'),
          ),
          OutlinedButton(onPressed: c.connect, child: const Text('Reconnect')),
        ],
      ),
    ),
    OutlinedButton(
      onPressed: () => Navigator.of(context).push(
        MaterialPageRoute(
          builder: (_) => Scaffold(
            appBar: AppBar(title: const Text('Device health')),
            body: ListView(
              padding: const EdgeInsets.all(16),
              children: [
                box(
                  'Source diagnostics',
                  fields({
                    ...r.raw,
                    'connection': c.stale ? 'Unavailable or stale' : 'Current',
                    'ipc_received': analysis['ipc_messages_received'],
                    'analysis_generated': analysis['generated_at'],
                  }),
                ),
              ],
            ),
          ),
        ),
      ),
      child: const Text('Open device health'),
    ),
    OutlinedButton(
      onPressed: loadSettings,
      child: const Text('Load source and simulation settings'),
    ),
    if (settingsError.isNotEmpty) Text(settingsError),
    if (serverSettings != null) ...[
      DropdownButtonFormField<String>(
        initialValue: serverSettings!['mode'] as String,
        decoration: const InputDecoration(labelText: 'Source mode'),
        items: const [
          DropdownMenuItem(value: 'simulation', child: Text('Simulation')),
          DropdownMenuItem(value: 'hardware', child: Text('Hardware')),
        ],
        onChanged: (v) => serverSettings!['mode'] = v,
      ),
      TextFormField(
        initialValue: serverSettings!['pi_url'] as String,
        decoration: const InputDecoration(labelText: 'Pi API URL'),
        onChanged: (v) => serverSettings!['pi_url'] = v,
      ),
      TextFormField(
        obscureText: true,
        decoration: const InputDecoration(
          labelText: 'Pi token (blank preserves saved token)',
        ),
        onChanged: (v) => serverSettings!['pi_token'] = v,
      ),
      FilledButton(
        onPressed: () async {
          try {
            await c.request('settings', body: serverSettings, method: 'PUT');
            if (mounted) {
              setState(() => settingsError = 'Settings saved');
            }
          } catch (e) {
            if (mounted) {
              setState(() => settingsError = e.toString());
            }
          }
        },
        child: const Text('Save source settings'),
      ),
      if (sim != null)
        DropdownButtonFormField<String>(
          initialValue: scenario,
          decoration: const InputDecoration(labelText: 'Simulation scenario'),
          items: (sim!['scenarios'] as List)
              .map(
                (s) => DropdownMenuItem(
                  value: s as String,
                  child: Text(readable(s)),
                ),
              )
              .toList(),
          onChanged: (v) => setState(() => scenario = v!),
        ),
      Wrap(
        spacing: 8,
        children: [
          OutlinedButton(
            onPressed: () => control('start'),
            child: const Text('Start'),
          ),
          OutlinedButton(
            onPressed: () => control('stop'),
            child: const Text('Stop'),
          ),
          OutlinedButton(
            onPressed: () => control('reset'),
            child: const Text('Recover'),
          ),
        ],
      ),
    ],
  ];
  @override
  Widget build(BuildContext context) {
    final titles = ['Overview', 'Sensors', 'Alerts', 'History', 'Settings'];
    final content = [
      overview,
      monitorWidgets,
      eventWidgets,
      historyWidgets,
      settingsWidgets,
    ][tab]();
    return Scaffold(
      appBar: AppBar(
        title: Text('SafePlace · ${titles[tab]}'),
        actions: [
          IconButton(
            icon: const Icon(Icons.smart_toy_outlined),
            tooltip: 'Home Assistant',
            onPressed: () => Navigator.of(context).push(
              MaterialPageRoute(builder: (_) => HomeAssistantScreen(client: c)),
            ),
          ),
          Icon(c.stale ? Icons.wifi_off : Icons.wifi),
          const SizedBox(width: 16),
        ],
      ),
      body: Column(
        children: [
          if (c.status['mode'] == 'simulation')
            Container(
              width: double.infinity,
              color: const Color(0xff432c65),
              padding: const EdgeInsets.all(9),
              child: const Text(
                'SIMULATION MODE',
                textAlign: TextAlign.center,
                style: TextStyle(
                  color: Color(0xffdfc4ff),
                  fontWeight: FontWeight.bold,
                ),
              ),
            ),
          if (c.stale)
            Container(
              width: double.infinity,
              padding: const EdgeInsets.all(10),
              color: Theme.of(context).colorScheme.surfaceContainerHighest,
              child: Text(
                'Unavailable or stale · last report ${localTime(r.timestamp)}',
              ),
            ),
          if ((r.raw['alarms'] as Json?)?['suspected_earthquake'] == true)
            Container(
              padding: const EdgeInsets.all(12),
              color: const Color(0xff612c39),
              child: const Text(
                'Strong shaking detected — suspected earthquake. Origin unconfirmed.',
                style: TextStyle(color: Colors.white),
              ),
            ),
          Expanded(
            child: ListView(
              padding: const EdgeInsets.all(14),
              children: content,
            ),
          ),
        ],
      ),
      bottomNavigationBar: NavigationBar(
        selectedIndex: tab,
        onDestinationSelected: (value) {
          setState(() => tab = value);
          if (value == 3) {
            unawaited(loadHistory());
          }
        },
        destinations: const [
          NavigationDestination(
            icon: Icon(Icons.dashboard_outlined),
            label: 'Home',
          ),
          NavigationDestination(icon: Icon(Icons.sensors), label: 'Sensors'),
          NavigationDestination(
            icon: Icon(Icons.notifications_outlined),
            label: 'Alerts',
          ),
          NavigationDestination(icon: Icon(Icons.history), label: 'History'),
          NavigationDestination(
            icon: Icon(Icons.settings_outlined),
            label: 'Settings',
          ),
        ],
      ),
    );
  }
}
