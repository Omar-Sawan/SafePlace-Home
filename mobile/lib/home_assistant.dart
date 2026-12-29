import 'dart:async';
import 'dart:math';

import 'package:material_ui/material_ui.dart';

import 'client.dart';
import 'edge_panel.dart';
import 'voice_controls.dart';

String homeId() => List.generate(
  16,
  (_) => Random.secure().nextInt(256).toRadixString(16).padLeft(2, '0'),
).join();

class HomeAssistantScreen extends StatefulWidget {
  final SafePlaceClient client;
  const HomeAssistantScreen({super.key, required this.client});
  @override
  State<HomeAssistantScreen> createState() => _HomeAssistantScreenState();
}

class _HomeAssistantScreenState extends State<HomeAssistantScreen> {
  Json home = {
    'devices': <dynamic>[],
    'commands': <dynamic>[],
    'schedules': <dynamic>[],
  };
  Json ai = {};
  List<dynamic> chats = [];
  final message = TextEditingController();
  Timer? timer;
  int tab = 0;
  bool busy = false, voiceBusy = false;
  String error = '', room = 'All rooms';
  String? retryId, retryText;
  SafePlaceClient get c => widget.client;
  List<dynamic> get devices => home['devices'] as List<dynamic>? ?? [];
  List<dynamic> get schedules => home['schedules'] as List<dynamic>? ?? [];
  String local(dynamic value) =>
      DateTime.tryParse('$value')?.toLocal().toString().split('.').first ??
      'Unavailable';
  @override
  void initState() {
    super.initState();
    unawaited(load());
    unawaited(initial());
    timer = Timer.periodic(const Duration(seconds: 2), (_) => load());
  }

  Future<void> initial() async {
    try {
      final history = await c.request('home/chat') as List;
      final status = await c.request('home/ai') as Json;
      if (mounted) {
        setState(() {
          chats = history;
          ai = status;
        });
      }
    } catch (e) {
      if (mounted) setState(() => error = e.toString());
    }
  }

  Future<void> load() async {
    try {
      final value = await c.request('home/state') as Json;
      if (mounted) {
        setState(
          () => home = {
            ...value,
            if (value['prototype_devices'] != null)
              'devices': value['prototype_devices'],
            if (value['prototype_devices'] != null) 'rooms': ['Prototype'],
          },
        );
      }
    } catch (e) {
      if (mounted) setState(() => error = e.toString());
    }
  }

  Future<dynamic> run(String path, Json body, [String method = 'POST']) async {
    if (busy) return null;
    setState(() {
      busy = true;
      error = '';
    });
    try {
      final result = await c.request('home/$path', body: body, method: method);
      await load();
      return result;
    } catch (e) {
      if (mounted) setState(() => error = e.toString());
      return null;
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  Future<Json?> send([String? voiceText]) async {
    final text = (voiceText ?? message.text).trim();
    if (text.isEmpty || busy) return null;
    if (retryText != text) {
      retryId = homeId();
      retryText = text;
    }
    final result = await run('chat', {'request_id': retryId, 'message': text});
    if (mounted && result != null) {
      setState(() {
        if (!chats.any((v) => v['id'] == result['id'])) chats.add(result);
        message.clear();
        retryId = null;
        retryText = null;
      });
    }
    return result is Map<String, dynamic> ? result : null;
  }

  Widget card(Widget child) => Card(
    child: Padding(padding: const EdgeInsets.all(16), child: child),
  );
  Widget confirmation(Json value) {
    final matches = (home['commands'] as List).where(
      (v) => v['id'] == value['id'],
    );
    final current = matches.isNotEmpty
        ? Map<String, dynamic>.from(matches.first)
        : value;
    if (current['status'] == 'awaiting_confirmation' &&
        current['can_confirm'] != false) {
      return FilledButton(
        onPressed: busy
            ? null
            : () => run('commands/${current['id']}/confirm', {}),
        child: const Text('Confirm unlock (check device mode)'),
      );
    }
    return value['status'] == 'awaiting_confirmation' &&
            current['status'] != value['status']
        ? Text(current['message']?.toString() ?? current['status'].toString())
        : const SizedBox.shrink();
  }

  Future<void> newSchedule([Json? existing]) async {
    String ident = existing?['device_id'] as String? ?? 'living-ac';
    String action = existing?['action'] as String? ?? 'off';
    int multiplier = 60;
    final delay = TextEditingController(text: '15');
    final accepted = await showDialog<bool>(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, change) => AlertDialog(
          title: Text(
            existing == null ? 'New device schedule' : 'Reschedule action',
          ),
          content: SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                if (existing == null)
                  DropdownButton<String>(
                    isExpanded: true,
                    value: ident,
                    items: devices
                        .map(
                          (d) => DropdownMenuItem<String>(
                            value: d['id'] as String,
                            child: Text(d['name'] as String),
                          ),
                        )
                        .toList(),
                    onChanged: (v) => change(() {
                      ident = v!;
                      action =
                          (devices.firstWhere(
                                        (d) => d['id'] == v,
                                      )['capabilities']
                                      as List)
                                  .first
                              as String;
                    }),
                  ),
                if (existing == null)
                  DropdownButton<String>(
                    isExpanded: true,
                    value: action,
                    items:
                        (devices.firstWhere(
                                  (d) => d['id'] == ident,
                                )['capabilities']
                                as List)
                            .where((v) => v != 'unlock')
                            .map(
                              (v) => DropdownMenuItem<String>(
                                value: v as String,
                                child: Text(v),
                              ),
                            )
                            .toList(),
                    onChanged: (v) => change(() => action = v!),
                  ),
                TextField(
                  controller: delay,
                  keyboardType: TextInputType.number,
                  decoration: const InputDecoration(labelText: 'Run after'),
                ),
                DropdownButton<int>(
                  isExpanded: true,
                  value: multiplier,
                  items: const [
                    DropdownMenuItem(value: 60, child: Text('Minutes')),
                    DropdownMenuItem(
                      value: 1,
                      child: Text('Seconds - demonstration'),
                    ),
                  ],
                  onChanged: (v) => change(() => multiplier = v!),
                ),
                const Text(
                  'Laptop must stay running and awake. Jobs over 30 seconds late expire. Unlocking cannot be scheduled.',
                ),
              ],
            ),
          ),
          actions: [
            TextButton(
              onPressed: () => Navigator.pop(ctx, false),
              child: const Text('Cancel'),
            ),
            FilledButton(
              onPressed: () {
                if ((int.tryParse(delay.text) ?? 0) > 0) {
                  Navigator.pop(ctx, true);
                }
              },
              child: const Text('Save'),
            ),
          ],
        ),
      ),
    );
    final seconds = (int.tryParse(delay.text) ?? 0) * multiplier;
    Future<void>.delayed(const Duration(seconds: 1), delay.dispose);
    if (accepted != true || !mounted) return;
    final due = DateTime.now()
        .toUtc()
        .add(Duration(seconds: seconds))
        .toIso8601String();
    if (existing == null) {
      await run('schedules', {
        'request_id': homeId(),
        'device_id': ident,
        'action': action,
        'due_at': due,
      });
    } else {
      await run('schedules/${existing['id']}', {'due_at': due}, 'PATCH');
    }
  }

  List<Widget> content() {
    if (tab == 0) {
      return [
        card(
          Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              const Text(
                'Local home assistant',
                style: TextStyle(fontSize: 22, fontWeight: FontWeight.bold),
              ),
              Text(
                ai['available'] == true ? 'Local AI ready' : 'AI unavailable or disabled. Recognized command shortcuts are labeled.',
              ),
              Text(
                '${ai['model'] ?? 'qwen3:4b'} · ${ai['num_gpu'] == 0 ? 'CPU' : 'Partial GPU'}',
              ),
              TextButton(
                onPressed: () async {
                  final cfg = await c.request('home/ai') as Json;
                  if (!mounted) return;
                  final cpu = await showDialog<bool>(
                    context: context,
                    builder: (ctx) => AlertDialog(
                      title: const Text('AI compute profile'),
                      content: const Text(
                        'CPU mode uses no GPU. Partial GPU mode uses up to 20 model layers. Monitor actual memory; the budget is 4 GB.',
                      ),
                      actions: [
                        TextButton(
                          onPressed: () => Navigator.pop(ctx, false),
                          child: const Text('Partial GPU'),
                        ),
                        TextButton(
                          onPressed: () => Navigator.pop(ctx, true),
                          child: const Text('CPU only'),
                        ),
                      ],
                    ),
                  );
                  if (cpu == null || !mounted) return;
                  await run('ai', {
                    'model': cfg['model'],
                    'num_ctx': 2048,
                    'num_gpu': cpu ? 0 : 20,
                    'enabled': true,
                    'chat_retention_days': cfg['chat_retention_days'],
                  }, 'PUT');
                  await initial();
                },
                child: const Text('AI compute settings'),
              ),
            ],
          ),
        ),
        if (chats.isEmpty)
          const Padding(
            padding: EdgeInsets.all(12),
            child: Text('Try: Open the fan or Close the door'),
          ),
        ...chats.map(
          (v) => card(
            Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  v['user'] as String,
                  textDirection:
                      RegExp(r'[\u0600-\u06FF]').hasMatch(v['user'] as String)
                      ? TextDirection.rtl
                      : TextDirection.ltr,
                  style: const TextStyle(fontWeight: FontWeight.bold),
                ),
                const Divider(),
                Text(
                  '${v['engine']} · ${v['status']}',
                  style: Theme.of(context).textTheme.labelSmall,
                ),
                SelectableText(v['reply'] as String),
                if (v['result'] is Map)
                  confirmation(Map<String, dynamic>.from(v['result'])),
                if (v['result']?['id'] != null)
                  Text(
                    'Reference: ${v['result']['id']}',
                    style: Theme.of(context).textTheme.labelSmall,
                  ),
              ],
            ),
          ),
        ),
        Wrap(
          spacing: 6,
          children:
              [
                    'Open the fan',
                    'Close the fan',
                    'Open the door',
                    'Close the door',
                    'Turn off the fan after 15 minutes',
                    'What is the gas reading?',
                  ]
                  .map(
                    (v) => ActionChip(
                      label: Text(v),
                      onPressed: () => message.text = v,
                    ),
                  )
                  .toList(),
        ),
      ];
    }
    if (tab == 1) {
      return [
        DropdownButton<String>(
          isExpanded: true,
          value: room,
          items: [
            'All rooms',
            ...(home['rooms'] as List? ?? []).cast<String>(),
          ].map((v) => DropdownMenuItem(value: v, child: Text(v))).toList(),
          onChanged: (v) => setState(() => room = v!),
        ),
        ...devices
            .where((d) => room == 'All rooms' || d['room'] == room)
            .map(
              (d) => card(
                Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      d['name'],
                      style: Theme.of(context).textTheme.titleLarge,
                    ),
                    Text(
                      '${d['mode']} · ${d['room']} · ${d['online'] ? 'online' : 'offline'}',
                    ),
                    Text(
                      d['state'],
                      style: Theme.of(context).textTheme.headlineMedium,
                    ),
                    Wrap(
                      spacing: 8,
                      children: (d['capabilities'] as List)
                          .map(
                            (a) => OutlinedButton(
                              onPressed: busy || d['online'] != true
                                  ? null
                                  : () => run('commands', {
                                      'request_id': homeId(),
                                      'device_id': d['id'],
                                      'action': a,
                                    }),
                              child: Text(a),
                            ),
                          )
                          .toList(),
                    ),
                    SwitchListTile(
                      contentPadding: EdgeInsets.zero,
                      title: const Text('Simulated connection online'),
                      value: d['online'] == true,
                      onChanged: busy
                          ? null
                          : (v) =>
                                run('devices/${d['id']}/online', {'online': v}),
                    ),
                    Text('Updated ${local(d['last_update'])}'),
                  ],
                ),
              ),
            ),
        ...(home['commands'] as List)
            .where(
              (c) =>
                  c['status'] == 'awaiting_confirmation' &&
                  c['can_confirm'] == true,
            )
            .map(
              (v) => card(
                Column(
                  children: [
                    Text(v['message']),
                    confirmation(Map<String, dynamic>.from(v)),
                  ],
                ),
              ),
            ),
        const Text(
          'Physical sensor readings remain under Sensors. These home controls never change alarm outputs or thresholds.',
        ),
      ];
    }
    if (tab == 2) {
      return [
        FilledButton.icon(
          onPressed: busy || devices.isEmpty ? null : () => newSchedule(),
          icon: const Icon(Icons.add_alarm),
          label: const Text('New schedule'),
        ),
        const Padding(
          padding: EdgeInsets.all(12),
          child: Text(
            'Times below use your phone timezone. The laptop owns execution, including while this app is closed.',
          ),
        ),
        if (schedules.isEmpty) const Text('No schedules yet.'),
        ...schedules.map(
          (s) => card(
            Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  '${s['device_id']} → ${s['action']}',
                  style: Theme.of(context).textTheme.titleMedium,
                ),
                Text('${s['mode']} · ${s['status']}'),
                Text('Due ${local(s['due_at'])}'),
                if ((s['status'] == 'pending' || s['status'] == 'sent'))
                  Text(
                    'Due in ${max(0, DateTime.parse(s['due_at']).difference(DateTime.now()).inSeconds)} seconds',
                  ),
                if ((s['status'] == 'pending' || s['status'] == 'sent'))
                  Wrap(
                    spacing: 8,
                    children: [
                      TextButton(
                        onPressed: busy
                            ? null
                            : () => run('schedules/${s['id']}', {
                                'cancel': true,
                              }, 'PATCH'),
                        child: const Text('Cancel'),
                      ),
                      TextButton(
                        onPressed: busy
                            ? null
                            : () => newSchedule(Map<String, dynamic>.from(s)),
                        child: const Text('Reschedule'),
                      ),
                    ],
                  ),
                Text('${s['message'] ?? ''}'),
                SelectableText('Reference: ${s['id']}'),
              ],
            ),
          ),
        ),
      ];
    }
    return [
      const Text(
        'Check receipt mode. Hardware acknowledgment does not verify physical movement.',
      ),
      ...(home['commands'] as List).map(
        (v) => card(
          Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text('${v['device_id']} → ${v['action']}'),
              Text('${v['mode']} · ${v['status']} · ${local(v['created_at'])}'),
              Text('${v['message']}'),
              Text((v['transitions'] as List).join(' → ')),
              SelectableText('Reference: ${v['id']}'),
            ],
          ),
        ),
      ),
      if ((home['commands'] as List).isEmpty) const Text('No commands yet.'),
    ];
  }

  @override
  void dispose() {
    timer?.cancel();
    message.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(
      title: const Text('SafePlace Home Assistant'),
      actions: [
        IconButton(
          onPressed: load,
          icon: const Icon(Icons.refresh),
          tooltip: 'Refresh home',
        ),
      ],
    ),
    body: Column(
      children: [
        Container(
          width: double.infinity,
          padding: const EdgeInsets.all(10),
          color: const Color(0xff432c65),
          child: const Text(
            'PROTOTYPE · FAN AND SERVO DOOR',
            textAlign: TextAlign.center,
            style: TextStyle(color: Colors.white, fontWeight: FontWeight.bold),
          ),
        ),
        if (error.isNotEmpty)
          MaterialBanner(
            content: Text(error),
            actions: [
              TextButton(
                onPressed: () => setState(() => error = ''),
                child: const Text('Dismiss'),
              ),
            ],
          ),
        Expanded(
          child: ListView(
            padding: const EdgeInsets.all(14),
            children: [
              if (tab == 0)
                PiEnvironmentPanel(
                  data: Map<String, dynamic>.from(home['edge'] ?? {}),
                  client: c,
                  reload: load,
                ),
              ...content(),
            ],
          ),
        ),
        if (tab == 0)
          VoiceControls(
            client: c,
            onText: (value) => setState(() => message.text = value),
            disabled: busy,
            onCommand: send,
            onBusyChanged: (value) {
              if (mounted) {
                setState(() => voiceBusy = value);
              }
            },
          ),
        if (tab == 0)
          SafeArea(
            top: false,
            child: Padding(
              padding: const EdgeInsets.all(10),
              child: Row(
                children: [
                  Expanded(
                    child: TextField(
                      controller: message,
                      enabled: !voiceBusy,
                      maxLength: 1500,
                      decoration: const InputDecoration(
                        hintText: 'Ask your home / اكتب طلبك',
                        counterText: '',
                      ),
                      onSubmitted: (_) => send(),
                    ),
                  ),
                  IconButton(
                    onPressed: busy || voiceBusy ? null : () => send(),
                    icon: busy
                        ? const SizedBox(
                            width: 22,
                            height: 22,
                            child: CircularProgressIndicator(),
                          )
                        : const Icon(Icons.send),
                    tooltip: 'Send message',
                  ),
                ],
              ),
            ),
          ),
      ],
    ),
    bottomNavigationBar: NavigationBar(
      selectedIndex: tab,
      onDestinationSelected: (v) => setState(() => tab = v),
      destinations: const [
        NavigationDestination(
          icon: Icon(Icons.chat_bubble_outline),
          label: 'Assistant',
        ),
        NavigationDestination(
          icon: Icon(Icons.home_outlined),
          label: 'Devices',
        ),
        NavigationDestination(icon: Icon(Icons.schedule), label: 'Schedules'),
        NavigationDestination(icon: Icon(Icons.receipt_long), label: 'History'),
      ],
    ),
  );
}
