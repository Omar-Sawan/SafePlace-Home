import 'package:material_ui/material_ui.dart';
import 'client.dart';

class PiEnvironmentPanel extends StatefulWidget {
  final Json data;
  final SafePlaceClient client;
  final Future<void> Function() reload;
  const PiEnvironmentPanel({super.key, required this.data, required this.client, required this.reload});
  @override
  State<PiEnvironmentPanel> createState() => _PiEnvironmentPanelState();
}

class _PiEnvironmentPanelState extends State<PiEnvironmentPanel> {
  String error = '';
  bool busy = false;
  Future<void> action(String path, Json body, [String method = 'POST']) async {
    if (busy) return;
    setState(() {busy = true; error = '';});
    try {
      await widget.client.request('edge/$path', body: body, method: method);
      await widget.reload();
    } catch (e) {if (mounted) setState(() => error = e.toString());}
    finally {if (mounted) setState(() => busy = false);}
  }
  Future<void> thresholds(Json node) async {
    final on = TextEditingController(text: '${node['rule']['on_c']}');
    final off = TextEditingController(text: '${node['rule']['off_c']}');
    final accepted = await showDialog<bool>(context: context, builder: (ctx) => AlertDialog(
      title: const Text('Cooling thresholds'),
      content: Column(mainAxisSize: MainAxisSize.min, children: [
        TextField(controller: on, keyboardType: TextInputType.number, decoration: const InputDecoration(labelText: 'Fan ON above °C')),
        TextField(controller: off, keyboardType: TextInputType.number, decoration: const InputDecoration(labelText: 'Fan OFF below °C')),
      ]),
      actions: [TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancel')),
        TextButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('Save'))],
    ));
    if (accepted == true) {
      await action('rules/${node['node_id']}', {...Map<String,dynamic>.from(node['rule']), 'on_c': double.tryParse(on.text), 'off_c': double.tryParse(off.text)}, 'PUT');
    }
    on.dispose(); off.dispose();
  }
  @override
  Widget build(BuildContext context) {
    final nodes = widget.data['nodes'] as List? ?? [];
    return Card(child: ExpansionTile(title: const Text('Pi sensors and automations'),
      subtitle: Text('${nodes.length} registered Pi devices'), children: [
        if (error.isNotEmpty) Padding(padding: const EdgeInsets.all(12), child: Text(error)),
        if (nodes.isEmpty) const Padding(padding: EdgeInsets.all(12), child: Text('Register a Pi from the web dashboard. No hardware readings are invented.')),
        ...nodes.map((value) {
          final n = Map<String,dynamic>.from(value);
          final rule = Map<String,dynamic>.from(n['rule']);
          return Padding(padding: const EdgeInsets.all(12), child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Text('${n['node_id']} · ${n['online'] == true ? 'online' : 'offline / stale'} · ${n['mode'] ?? 'not connected'}'),
            Text('${n['clothing']}'),
            ...Map<String,dynamic>.from(n['sensors'] ?? {}).entries.where((e) => !['fan_rpm','fan_spinning'].contains(e.key)).map((e) => Text('${e.key}: ${n['online'] == true ? e.value ?? 'unavailable' : 'stale / unavailable'}')),
            Text('Outputs: ${n['outputs'] ?? 'unknown'}'),
            const Text('Fan ON/OFF only. Output acknowledgment does not verify fan rotation.'),
            SwitchListTile(title: const Text('Automatic fan cooling'), value: rule['enabled'] == true,
              onChanged: busy ? null : (v) => action('rules/${n['node_id']}', {...rule,'enabled':v}, 'PUT')),
            ...['motion_armed','require_motion','vacancy_off'].map((key) => SwitchListTile(title: Text({'motion_armed':'Arm motion alerts','require_motion':'Require recent motion for automatic cooling','vacancy_off':'Stop fan after no-motion timeout'}[key]!), value: rule[key] == true, onChanged: busy ? null : (v) => action('rules/${n['node_id']}', {...rule,key:v}, 'PUT'))),
            TextButton(onPressed: busy ? null : () => thresholds(n), child: Text('Edit thresholds: ${rule['on_c']} / ${rule['off_c']} °C')),
            TextButton(onPressed: busy ? null : () => action('resume/${n['node_id']}', {}), child: const Text('End manual override')),
            const Text('Use web commissioning controls after verifying pins and power on the Pi.'),
          ]));
        }),
        ...((widget.data['events'] as List? ?? []).take(10).map((e) => ListTile(title: Text('${e['type']}: ${e['message']}'), subtitle: Text('${e['timestamp']} · ${e['mode']}')))),
      ]));
  }
}
