import 'dart:math' as math;

import 'package:flutter/material.dart';

import 'design_tokens.dart';

class SnPlateMark extends StatelessWidget {
  const SnPlateMark({
    required this.size,
    this.color = SnColors.primary,
    super.key,
  });

  final double size;
  final Color color;

  @override
  Widget build(BuildContext context) => SizedBox.square(
    dimension: size,
    child: CustomPaint(painter: _SnPlateMarkPainter(color)),
  );
}

class _SnPlateMarkPainter extends CustomPainter {
  const _SnPlateMarkPainter(this.color);

  final Color color;

  @override
  void paint(Canvas canvas, Size size) {
    final scale = size.shortestSide / 48;
    final center = Offset(size.width * 0.5, size.height * 26 / 48);
    final rimPaint = Paint()
      ..color = color
      ..style = PaintingStyle.stroke
      ..strokeWidth = 5 * scale
      ..strokeCap = StrokeCap.round;
    final rim = Rect.fromCircle(center: center, radius: 14 * scale);
    canvas.drawArc(rim, -math.pi / 18, 70.86 / 14, false, rimPaint);

    final scanCorner = Path()
      ..moveTo(32 * scale, 5 * scale)
      ..lineTo(43 * scale, 5 * scale)
      ..lineTo(43 * scale, 16 * scale);
    canvas.drawPath(
      scanCorner,
      Paint()
        ..color = color
        ..style = PaintingStyle.stroke
        ..strokeWidth = 5 * scale
        ..strokeCap = StrokeCap.round
        ..strokeJoin = StrokeJoin.round,
    );
    canvas.drawCircle(center, 5 * scale, Paint()..color = color);
  }

  @override
  bool shouldRepaint(covariant _SnPlateMarkPainter oldDelegate) =>
      oldDelegate.color != color;
}
