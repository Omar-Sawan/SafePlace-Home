import 'dart:math' as math;

import 'package:material_ui/material_ui.dart';

import 'client.dart';

class SensorChart extends StatelessWidget {
  final String title;
  final String unit;
  final List<Json> rows;
  final List<String> keys;
  final Json? forecast;
  const SensorChart({
    super.key,
    required this.title,
    required this.unit,
    required this.rows,
    required this.keys,
    this.forecast,
  });

  double? read(Json row, String key) {
    dynamic value;
    if (['x', 'y', 'z'].contains(key)) {
      value = (row['acceleration_g'] as Json?)?[key];
    } else {
      value = row[key];
    }
    return value is num && value.isFinite ? value.toDouble() : null;
  }

  @override
  Widget build(BuildContext context) {
    const colors = [Color(0xff61dfb2), Color(0xff8d9bff), Color(0xfff5b966)];
    final series = keys
        .map((key) => rows.map((row) => read(row, key)).toList())
        .toList();
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(18),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              '$title ($unit)',
              style: Theme.of(context).textTheme.titleMedium,
            ),
            const SizedBox(height: 16),
            if (rows.isEmpty)
              const SizedBox(
                height: 120,
                child: Center(child: Text('Waiting for measurements')),
              )
            else
              SizedBox(
                height: 160,
                width: double.infinity,
                child: Semantics(
                  label: '$title chart. ${rows.length} source samples.',
                  child: CustomPaint(
                    painter: PlotPainter(
                      series,
                      colors,
                      forecast?['available'] == true
                          ? (forecast?['projected'] as num?)?.toDouble()
                          : null,
                      Theme.of(context).colorScheme.onSurface
                          .withValues(alpha: .15),
                    ),
                  ),
                ),
              ),
            const SizedBox(height: 12),
            Wrap(
              spacing: 12,
              children: [
                for (var i = 0; i < keys.length; i++)
                  Text(
                    keys[i].replaceAll('_', ' '),
                    style: TextStyle(fontSize: 12, color: colors[i]),
                  ),
                if (forecast?['available'] == true)
                  const Text(
                    'Forecast · dashed',
                    style: TextStyle(fontSize: 12, color: Color(0xff8d9bff)),
                  ),
              ],
            ),
            if (rows.isNotEmpty)
              Text(
                '${DateTime.tryParse(rows.first['timestamp']?.toString() ?? '')?.toLocal()} — ${DateTime.tryParse(rows.last['timestamp']?.toString() ?? '')?.toLocal()}',
                style: Theme.of(context).textTheme.bodySmall,
              ),
          ],
        ),
      ),
    );
  }
}

class PlotPainter extends CustomPainter {
  final List<List<double?>> series;
  final List<Color> colors;
  final double? forecast;
  final Color grid;
  PlotPainter(this.series, this.colors, this.forecast, this.grid);

  @override
  void paint(Canvas canvas, Size size) {
    final values = series.expand((s) => s).whereType<double>().toList();
    if (forecast != null) {
      values.add(forecast!);
    }
    if (values.isEmpty) {
      return;
    }
    final low = values.reduce(math.min);
    final high = values.reduce(math.max);
    final span = math.max(.001, high - low);
    final top = high + span * .15;
    final bottom = low - span * .15;
    final paint = Paint()
      ..strokeWidth = 1
      ..color = grid;
    for (var i = 0; i < 4; i++) {
      final y = size.height * i / 3;
      canvas.drawLine(Offset(0, y), Offset(size.width, y), paint);
      final text = TextPainter(
        text: TextSpan(
          text: (top - (top - bottom) * i / 3).toStringAsFixed(3),
          style: TextStyle(
            color: colors.first.withValues(alpha: .8),
            fontSize: 10,
          ),
        ),
        textDirection: TextDirection.ltr,
      )..layout();
      text.paint(canvas, Offset(0, y.clamp(0, size.height - 12)));
    }
    double y(double v) => size.height * (top - v) / (top - bottom);
    final width = forecast == null ? size.width : size.width * .82;
    for (var k = 0; k < series.length; k++) {
      final path = Path();
      var open = false;
      final points = series[k];
      for (var i = 0; i < points.length; i++) {
        if (points[i] == null) {
          open = false;
          continue;
        }
        final x = width * i / math.max(1, points.length - 1);
        if (!open) {
          path.moveTo(x, y(points[i]!));
          open = true;
        } else {
          path.lineTo(x, y(points[i]!));
        }
      }
      canvas.drawPath(
        path,
        Paint()
          ..color = colors[k % colors.length]
          ..style = PaintingStyle.stroke
          ..strokeWidth = 2,
      );
    }
    final last = series.first.last;
    if (forecast != null && last != null) {
      final start = Offset(width, y(last));
      final end = Offset(size.width, y(forecast!));
      final distance = (end - start).distance;
      for (double d = 0; d < distance; d += 10) {
        canvas.drawLine(
          Offset.lerp(start, end, d / distance)!,
          Offset.lerp(start, end, math.min(d + 5, distance) / distance)!,
          Paint()
            ..color = colors[1]
            ..strokeWidth = 2,
        );
      }
    }
  }

  @override
  bool shouldRepaint(covariant PlotPainter oldDelegate) => true;
}
