import 'dart:math' as math;

import 'package:flutter/material.dart';

import 'design_tokens.dart';
import 'sn_plate_mark.dart';

enum SnBackdropVariant { welcome, auth, today, scan, diary, trends, profile }

/// Subtle, screen-specific Crimson Editorial background motif.
/// Decorative only — never implies recognized or logged food.
class SnEditorialBackdrop extends StatelessWidget {
  const SnEditorialBackdrop({
    required this.variant,
    required this.child,
    super.key,
  });

  final SnBackdropVariant variant;
  final Widget child;

  @override
  Widget build(BuildContext context) {
    return Stack(
      children: [
        Positioned.fill(
          child: IgnorePointer(
            child: ExcludeSemantics(
              child: CustomPaint(painter: _EditorialBackdropPainter(variant)),
            ),
          ),
        ),
        child,
      ],
    );
  }
}

class _EditorialBackdropPainter extends CustomPainter {
  const _EditorialBackdropPainter(this.variant);

  final SnBackdropVariant variant;

  @override
  void paint(Canvas canvas, Size size) {
    final w = size.width;
    final h = size.height;

    // Keep motifs inside the page body; large plate arcs must not paint over
    // the persistent app header or navigation bar.
    canvas.save();
    canvas.clipRect(Offset.zero & size);

    final creamBlob = Paint()
      ..color = SnColors.cream.withValues(alpha: 0.44)
      ..style = PaintingStyle.fill;
    final blushBlob = Paint()
      ..color = SnColors.soft.withValues(alpha: 0.40)
      ..style = PaintingStyle.fill;
    final arcLine = Paint()
      ..color = SnColors.border
      ..style = PaintingStyle.stroke
      ..strokeWidth = 1.6
      ..strokeCap = StrokeCap.round;
    final monoInk = Paint()
      ..color = SnColors.ink.withValues(alpha: 0.14)
      ..style = PaintingStyle.stroke
      ..strokeWidth = 1.6
      ..strokeCap = StrokeCap.round
      ..strokeJoin = StrokeJoin.round;
    final monoPrimary = Paint()
      ..color = SnColors.primary.withValues(alpha: 0.18)
      ..style = PaintingStyle.stroke
      ..strokeWidth = 1.6
      ..strokeCap = StrokeCap.round
      ..strokeJoin = StrokeJoin.round;

    switch (variant) {
      case SnBackdropVariant.welcome:
        final topCurve = Path()
          ..moveTo(0, 0)
          ..lineTo(w, 0)
          ..lineTo(w, h * 0.24)
          ..quadraticBezierTo(w * 0.62, h * 0.30, 0, h * 0.16)
          ..close();
        canvas.drawPath(topCurve, creamBlob);
        canvas.drawCircle(Offset(w * 0.88, h * 0.82), 92, blushBlob);
        canvas.drawCircle(Offset(w * 0.88, h * 0.82), 116, arcLine);
      case SnBackdropVariant.auth:
        canvas.drawCircle(Offset(w * 0.92, 64), 118, creamBlob);
        canvas.drawCircle(Offset(w * 0.92, 64), 138, arcLine);
        _drawGrainStalk(canvas, Offset(w * 0.86, 52), 0.9, monoPrimary);
        canvas.drawCircle(Offset(24, h * 0.86), 72, blushBlob);
      case SnBackdropVariant.today:
        canvas.drawCircle(Offset(w * 0.92, 48), 112, creamBlob);
        canvas.drawArc(
          Rect.fromCircle(center: Offset(w * 0.92, 48), radius: 134),
          math.pi * 0.45,
          math.pi * 0.75,
          false,
          arcLine,
        );
        _drawLeafSprig(canvas, Offset(w * 0.86, 58), monoPrimary);
        canvas.drawCircle(Offset(12, h * 0.72), 68, blushBlob);
        _drawCherryPair(canvas, Offset(28, h * 0.84), monoPrimary);
        _drawFork(canvas, Offset(w - 26, h * 0.78), 40, monoInk);
        canvas.drawArc(
          Rect.fromCircle(center: Offset(w + 29, h * 0.79), radius: 85),
          math.pi * .56,
          math.pi * .68,
          false,
          arcLine,
        );
      case SnBackdropVariant.scan:
        // Overhead table-mat corner arcs
        canvas.drawCircle(Offset(w * 0.90, 56), 96, blushBlob);
        canvas.drawCircle(Offset(w * 0.90, 56), 118, arcLine);
        _drawFork(canvas, Offset(w * 0.88, 34), 38, monoInk);
        canvas.drawCircle(Offset(18, h * 0.78), 84, creamBlob);
      case SnBackdropVariant.diary:
        canvas.drawCircle(Offset(w * 0.90, 54), 104, creamBlob);
        _drawCherryPair(canvas, Offset(w * 0.86, 54), monoPrimary);
        canvas.drawCircle(Offset(20, h * 0.80), 76, blushBlob);
        canvas.drawArc(
          Rect.fromCircle(center: Offset(20, h * 0.80), radius: 98),
          -math.pi * 0.4,
          math.pi * 0.7,
          false,
          arcLine,
        );
      case SnBackdropVariant.trends:
        canvas.drawCircle(Offset(w * 0.90, 44), 92, creamBlob);
        canvas.drawCircle(Offset(w * 0.90, 44), 114, arcLine);
        _drawGrainStalk(canvas, Offset(w * 0.87, 46), 0.85, monoInk);
      case SnBackdropVariant.profile:
        canvas.drawCircle(Offset(w * 0.92, 54), 98, blushBlob);
        canvas.drawCircle(Offset(w * 0.92, 54), 120, arcLine);
        canvas.drawCircle(Offset(18, h * 0.84), 78, creamBlob);
    }
    canvas.restore();
  }

  @override
  bool shouldRepaint(covariant _EditorialBackdropPainter oldDelegate) =>
      oldDelegate.variant != variant;
}

void _drawLeafSprig(Canvas canvas, Offset origin, Paint paint) {
  final stem = Path()
    ..moveTo(origin.dx - 12, origin.dy + 16)
    ..quadraticBezierTo(origin.dx, origin.dy, origin.dx + 14, origin.dy - 14);
  canvas.drawPath(stem, paint);
  canvas.drawOval(
    Rect.fromCenter(
      center: origin + const Offset(-4, -2),
      width: 12,
      height: 6,
    ),
    paint,
  );
  canvas.drawOval(
    Rect.fromCenter(
      center: origin + const Offset(8, 4),
      width: 11,
      height: 5.5,
    ),
    paint,
  );
}

void _drawGrainStalk(Canvas canvas, Offset origin, double scale, Paint paint) {
  canvas.save();
  canvas.translate(origin.dx, origin.dy);
  canvas.scale(scale);
  canvas.drawLine(const Offset(10, -16), const Offset(-8, 18), paint);
  canvas.drawOval(
    Rect.fromCenter(center: const Offset(3, -8), width: 8, height: 4.5),
    paint,
  );
  canvas.drawOval(
    Rect.fromCenter(center: const Offset(-2, 3), width: 8, height: 4.5),
    paint,
  );
  canvas.restore();
}

void _drawCherryPair(Canvas canvas, Offset origin, Paint paint) {
  canvas.drawCircle(origin + const Offset(-8, 8), 6.5, paint);
  canvas.drawCircle(origin + const Offset(8, 10), 6.5, paint);
  final stems = Path()
    ..moveTo(origin.dx - 8, origin.dy + 1.5)
    ..quadraticBezierTo(
      origin.dx - 2,
      origin.dy - 10,
      origin.dx + 2,
      origin.dy - 14,
    )
    ..quadraticBezierTo(
      origin.dx + 6,
      origin.dy - 6,
      origin.dx + 8,
      origin.dy + 3.5,
    );
  canvas.drawPath(stems, paint);
}

void _drawFork(Canvas canvas, Offset top, double length, Paint paint) {
  canvas.drawLine(top, Offset(top.dx, top.dy + length), paint);
  canvas.drawLine(
    Offset(top.dx - 4.5, top.dy),
    Offset(top.dx - 4.5, top.dy + 14),
    paint,
  );
  canvas.drawLine(
    Offset(top.dx + 4.5, top.dy),
    Offset(top.dx + 4.5, top.dy + 14),
    paint,
  );
  canvas.drawArc(
    Rect.fromLTWH(top.dx - 4.5, top.dy + 9, 9, 9),
    0,
    math.pi,
    false,
    paint,
  );
}

/// Original Crimson Editorial vector artwork for Welcome:
/// plate-ring/scan-corner/center-dot brand mark surrounded by layered warm
/// organic curves and monoline food/utensil line art. Symbolic only.
class SnWelcomeIllustration extends StatelessWidget {
  const SnWelcomeIllustration({this.size = 224, super.key});

  final double size;

  @override
  Widget build(BuildContext context) {
    return Semantics(
      label: 'Smart Nutrition editorial plate and food line-art illustration',
      image: true,
      child: SizedBox.square(
        dimension: size,
        child: Stack(
          alignment: Alignment.center,
          children: [
            CustomPaint(
              size: Size.square(size),
              painter: const _WelcomeLineArtPainter(),
            ),
            SnPlateMark(size: size * 0.33, color: SnColors.primary),
          ],
        ),
      ),
    );
  }
}

class _WelcomeLineArtPainter extends CustomPainter {
  const _WelcomeLineArtPainter();

  @override
  void paint(Canvas canvas, Size size) {
    final s = size.shortestSide / 224.0;
    final center = Offset(size.width / 2, size.height / 2);

    // Layered organic warm cream & blush halos
    canvas.drawCircle(
      center + Offset(-6 * s, 4 * s),
      96 * s,
      Paint()..color = SnColors.cream.withValues(alpha: 0.72),
    );
    canvas.drawCircle(
      center + Offset(10 * s, -6 * s),
      84 * s,
      Paint()..color = SnColors.soft.withValues(alpha: 0.55),
    );
    // Crisp white plate disc
    canvas.drawCircle(center, 70 * s, Paint()..color = SnColors.canvas);
    // Outer & inner plate rim
    canvas.drawCircle(
      center,
      70 * s,
      Paint()
        ..color = SnColors.border
        ..style = PaintingStyle.stroke
        ..strokeWidth = 1.6 * s,
    );
    canvas.drawCircle(
      center,
      57 * s,
      Paint()
        ..color = SnColors.soft
        ..style = PaintingStyle.stroke
        ..strokeWidth = 1.4 * s,
    );

    final mono = Paint()
      ..color = SnColors.ink.withValues(alpha: 0.55)
      ..style = PaintingStyle.stroke
      ..strokeWidth = 1.6 * s
      ..strokeCap = StrokeCap.round
      ..strokeJoin = StrokeJoin.round;

    final accentMono = Paint()
      ..color = SnColors.primary.withValues(alpha: 0.68)
      ..style = PaintingStyle.stroke
      ..strokeWidth = 1.6 * s
      ..strokeCap = StrokeCap.round
      ..strokeJoin = StrokeJoin.round;

    // Left: monoline fork
    _drawFork(canvas, Offset(20 * s, 82 * s), 60 * s, mono);

    // Right: monoline knife
    final knifeX = 204 * s;
    canvas.drawLine(Offset(knifeX, 114 * s), Offset(knifeX, 142 * s), mono);
    final blade = Path()
      ..moveTo(knifeX, 114 * s)
      ..lineTo(knifeX, 82 * s)
      ..quadraticBezierTo(knifeX - 8 * s, 94 * s, knifeX - 2 * s, 114 * s)
      ..close();
    canvas.drawPath(blade, mono);

    // Top-right: monoline strawberry
    final sb = Path()
      ..moveTo(178 * s, 34 * s)
      ..cubicTo(186 * s, 30 * s, 193 * s, 37 * s, 189 * s, 46 * s)
      ..cubicTo(186 * s, 52 * s, 179 * s, 56 * s, 178 * s, 57 * s)
      ..cubicTo(177 * s, 56 * s, 170 * s, 52 * s, 167 * s, 46 * s)
      ..cubicTo(163 * s, 37 * s, 170 * s, 30 * s, 178 * s, 34 * s)
      ..close();
    canvas.drawPath(sb, accentMono);
    canvas.drawLine(Offset(173 * s, 32 * s), Offset(183 * s, 32 * s), mono);

    // Bottom-right: monoline grain stalk
    _drawGrainStalk(canvas, Offset(180 * s, 174 * s), s, mono);

    // Top-left: monoline cherry pair
    _drawCherryPair(canvas, Offset(44 * s, 42 * s), accentMono);

    // Bottom-left: monoline tomato
    canvas.drawCircle(Offset(44 * s, 176 * s), 10 * s, accentMono);
    canvas.drawLine(Offset(40 * s, 166 * s), Offset(48 * s, 166 * s), mono);

    // Top-center: blueberry
    canvas.drawCircle(Offset(112 * s, 18 * s), 7 * s, mono);
  }

  @override
  bool shouldRepaint(covariant _WelcomeLineArtPainter oldDelegate) => false;
}

/// Compact editorial crest for Sign In / Create Account headers.
class SnAuthHeaderArt extends StatelessWidget {
  const SnAuthHeaderArt({this.size = 64, super.key});

  final double size;

  @override
  Widget build(BuildContext context) {
    return ExcludeSemantics(
      child: SizedBox(
        width: size * 2.2,
        height: size,
        child: CustomPaint(painter: _AuthHeaderArtPainter(size: size)),
      ),
    );
  }
}

class _AuthHeaderArtPainter extends CustomPainter {
  const _AuthHeaderArtPainter({required this.size});

  final double size;

  @override
  void paint(Canvas canvas, Size canvasSize) {
    final cy = canvasSize.height / 2;
    final cx = size / 2;
    canvas.drawCircle(
      Offset(cx + 8, cy),
      size * 0.48,
      Paint()..color = SnColors.cream.withValues(alpha: 0.72),
    );
    canvas.drawCircle(
      Offset(cx, cy),
      size * 0.44,
      Paint()..color = SnColors.canvas,
    );
    canvas.drawCircle(
      Offset(cx, cy),
      size * 0.44,
      Paint()
        ..color = SnColors.border
        ..style = PaintingStyle.stroke
        ..strokeWidth = 1.5,
    );
    // Mini plate mark inside circle
    final s = (size * 0.52) / 48.0;
    final markCenter = Offset(cx, cy + 2 * s);
    canvas.drawArc(
      Rect.fromCircle(center: markCenter, radius: 14 * s),
      -math.pi / 18,
      70.86 / 14,
      false,
      Paint()
        ..color = SnColors.primary
        ..style = PaintingStyle.stroke
        ..strokeWidth = 5 * s
        ..strokeCap = StrokeCap.round,
    );
    canvas.drawCircle(markCenter, 5 * s, Paint()..color = SnColors.primary);

    // Decorative leaf sprig & grain beside crest
    final accent = Paint()
      ..color = SnColors.primary.withValues(alpha: 0.45)
      ..style = PaintingStyle.stroke
      ..strokeWidth = 1.6
      ..strokeCap = StrokeCap.round;
    _drawLeafSprig(canvas, Offset(size + 18, cy), accent);
    _drawGrainStalk(canvas, Offset(size + 52, cy), 0.9, accent);
  }

  @override
  bool shouldRepaint(covariant _AuthHeaderArtPainter oldDelegate) =>
      oldDelegate.size != size;
}

/// Editorial food-journal focal artwork for Today's empty/preview state.
/// Editorial place setting behind the daily energy dial.
class SnTodayTableArt extends StatelessWidget {
  const SnTodayTableArt({super.key});

  @override
  Widget build(BuildContext context) => const IgnorePointer(
    child: ExcludeSemantics(child: CustomPaint(painter: _TodayTablePainter())),
  );
}

class _TodayTablePainter extends CustomPainter {
  const _TodayTablePainter();

  @override
  void paint(Canvas canvas, Size size) {
    final rose = Paint()..color = SnColors.soft.withValues(alpha: 0.65);
    final line = Paint()
      ..color = SnColors.primary.withValues(alpha: 0.36)
      ..style = PaintingStyle.stroke
      ..strokeWidth = 1.1
      ..strokeCap = StrokeCap.round;
    final center = Offset(64, size.height / 2);
    canvas.drawCircle(center, 55, rose);
    canvas.drawCircle(
      center,
      57,
      line..color = SnColors.primary.withValues(alpha: 0.15),
    );
    line.color = SnColors.primary.withValues(alpha: 0.36);
    _drawCherryPair(canvas, Offset(27, 19), line);
    _drawGrainStalk(canvas, Offset(100, size.height - 17), .67, line);
    final corner = Offset(size.width - 14, size.height - 15);
    _drawLeafSprig(
      canvas,
      corner,
      line..color = SnColors.primary.withValues(alpha: 0.16),
    );
  }

  @override
  bool shouldRepaint(covariant _TodayTablePainter oldDelegate) => false;
}

class SnTodayJournalArt extends StatelessWidget {
  const SnTodayJournalArt({this.height = 172, super.key});

  final double height;

  @override
  Widget build(BuildContext context) {
    return ExcludeSemantics(
      child: SizedBox(
        height: height,
        width: double.infinity,
        child: CustomPaint(painter: const _TodayJournalArtPainter()),
      ),
    );
  }
}

class _TodayJournalArtPainter extends CustomPainter {
  const _TodayJournalArtPainter();

  @override
  void paint(Canvas canvas, Size size) {
    final cx = size.width / 2;
    final cy = size.height / 2;
    final s = math.min(size.width / 300, size.height / 172);

    // Warm organic backdrop discs
    canvas.drawCircle(
      Offset(cx - 26 * s, cy + 4 * s),
      68 * s,
      Paint()..color = SnColors.cream.withValues(alpha: 0.72),
    );
    canvas.drawCircle(
      Offset(cx + 38 * s, cy - 8 * s),
      56 * s,
      Paint()..color = SnColors.soft.withValues(alpha: 0.65),
    );

    final inkStroke = Paint()
      ..color = SnColors.ink.withValues(alpha: 0.65)
      ..style = PaintingStyle.stroke
      ..strokeWidth = 1.8 * s
      ..strokeCap = StrokeCap.round
      ..strokeJoin = StrokeJoin.round;
    final crimsonStroke = Paint()
      ..color = SnColors.primary
      ..style = PaintingStyle.stroke
      ..strokeWidth = 1.8 * s
      ..strokeCap = StrokeCap.round
      ..strokeJoin = StrokeJoin.round;

    // Open journal card in center-left
    final bookRect = RRect.fromRectAndRadius(
      Rect.fromCenter(
        center: Offset(cx - 12 * s, cy),
        width: 112 * s,
        height: 84 * s,
      ),
      Radius.circular(12 * s),
    );
    canvas.drawRRect(bookRect, Paint()..color = SnColors.canvas);
    canvas.drawRRect(bookRect, inkStroke);
    // Center spine
    canvas.drawLine(
      Offset(cx - 12 * s, cy - 42 * s),
      Offset(cx - 12 * s, cy + 42 * s),
      Paint()
        ..color = SnColors.border
        ..strokeWidth = 1.5 * s,
    );
    // Bookmark ribbon
    final ribbon = Path()
      ..moveTo(cx + 22 * s, cy - 42 * s)
      ..lineTo(cx + 22 * s, cy - 16 * s)
      ..lineTo(cx + 28 * s, cy - 22 * s)
      ..lineTo(cx + 34 * s, cy - 16 * s)
      ..lineTo(cx + 34 * s, cy - 42 * s)
      ..close();
    canvas.drawPath(ribbon, Paint()..color = SnColors.primary);

    // Journal ruled lines on left page
    for (var i = 0; i < 3; i++) {
      final y = cy - 18 * s + i * 16 * s;
      canvas.drawLine(
        Offset(cx - 54 * s, y),
        Offset(cx - 24 * s, y),
        crimsonStroke,
      );
    }

    // Small side plate on right
    final plateCenter = Offset(cx + 56 * s, cy + 16 * s);
    canvas.drawCircle(plateCenter, 34 * s, Paint()..color = SnColors.canvas);
    canvas.drawCircle(plateCenter, 34 * s, inkStroke);
    canvas.drawCircle(
      plateCenter,
      23 * s,
      Paint()
        ..color = SnColors.soft
        ..style = PaintingStyle.stroke
        ..strokeWidth = 1.6 * s,
    );

    // Botanical accents
    _drawLeafSprig(canvas, Offset(cx - 86 * s, cy - 34 * s), crimsonStroke);
    _drawCherryPair(canvas, Offset(cx + 68 * s, cy - 42 * s), crimsonStroke);
    _drawGrainStalk(canvas, Offset(cx + 96 * s, cy + 12 * s), s, inkStroke);
  }

  @override
  bool shouldRepaint(covariant _TodayJournalArtPainter oldDelegate) => false;
}

/// Original overhead camera + scale platform + plate focal artwork for Scan-ready.
class SnScanRigArt extends StatelessWidget {
  const SnScanRigArt({this.height = 176, super.key});

  final double height;

  @override
  Widget build(BuildContext context) {
    return ExcludeSemantics(
      child: SizedBox(
        height: height,
        width: double.infinity,
        child: CustomPaint(painter: const _ScanRigArtPainter()),
      ),
    );
  }
}

class _ScanRigArtPainter extends CustomPainter {
  const _ScanRigArtPainter();

  @override
  void paint(Canvas canvas, Size size) {
    final cx = size.width / 2;
    final cy = size.height / 2;
    final s = math.min(size.width / 300, size.height / 176);

    // Warm cream & blush backing
    canvas.drawCircle(
      Offset(cx, cy + 4 * s),
      72 * s,
      Paint()..color = SnColors.cream.withValues(alpha: 0.68),
    );
    canvas.drawCircle(
      Offset(cx - 48 * s, cy - 12 * s),
      44 * s,
      Paint()..color = SnColors.soft.withValues(alpha: 0.6),
    );

    final inkStroke = Paint()
      ..color = SnColors.ink.withValues(alpha: 0.68)
      ..style = PaintingStyle.stroke
      ..strokeWidth = 1.8 * s
      ..strokeCap = StrokeCap.round
      ..strokeJoin = StrokeJoin.round;
    final crimsonStroke = Paint()
      ..color = SnColors.primary
      ..style = PaintingStyle.stroke
      ..strokeWidth = 2.0 * s
      ..strokeCap = StrokeCap.round
      ..strokeJoin = StrokeJoin.round;

    // Rounded scale platform card
    final platform = RRect.fromRectAndRadius(
      Rect.fromCenter(
        center: Offset(cx, cy + 10 * s),
        width: 136 * s,
        height: 102 * s,
      ),
      Radius.circular(20 * s),
    );
    canvas.drawRRect(platform, Paint()..color = SnColors.canvas);
    canvas.drawRRect(platform, inkStroke);

    // Centered plate on scale
    final plateCenter = Offset(cx, cy + 10 * s);
    canvas.drawCircle(plateCenter, 35 * s, Paint()..color = SnColors.warm);
    canvas.drawCircle(plateCenter, 35 * s, inkStroke);
    canvas.drawCircle(
      plateCenter,
      24 * s,
      Paint()
        ..color = SnColors.soft
        ..style = PaintingStyle.stroke
        ..strokeWidth = 1.6 * s,
    );

    // Viewfinder corner brackets inside platform
    const bLen = 10.0;
    final left = cx - 54 * s;
    final right = cx + 54 * s;
    final top = cy - 28 * s;
    final bottom = cy + 48 * s;
    final corners = Path()
      ..moveTo(left, top + bLen * s)
      ..lineTo(left, top)
      ..lineTo(left + bLen * s, top)
      ..moveTo(right - bLen * s, top)
      ..lineTo(right, top)
      ..lineTo(right, top + bLen * s)
      ..moveTo(right, bottom - bLen * s)
      ..lineTo(right, bottom)
      ..lineTo(right - bLen * s, bottom)
      ..moveTo(left + bLen * s, bottom)
      ..lineTo(left, bottom)
      ..lineTo(left, bottom - bLen * s);
    canvas.drawPath(corners, crimsonStroke);

    // Overhead camera badge above platform
    final camRect = RRect.fromRectAndRadius(
      Rect.fromCenter(
        center: Offset(cx, cy - 56 * s),
        width: 34 * s,
        height: 22 * s,
      ),
      Radius.circular(6 * s),
    );
    canvas.drawRRect(camRect, Paint()..color = SnColors.canvas);
    canvas.drawRRect(camRect, inkStroke);
    canvas.drawCircle(Offset(cx, cy - 56 * s), 5.5 * s, crimsonStroke);

    // Produce accents beside scale
    _drawLeafSprig(canvas, Offset(cx - 94 * s, cy + 28 * s), crimsonStroke);
    _drawFork(canvas, Offset(cx + 92 * s, cy - 16 * s), 48 * s, inkStroke);
  }

  @override
  bool shouldRepaint(covariant _ScanRigArtPainter oldDelegate) => false;
}

/// System & device bridge focal artwork for Profile/System screens.
class SnProfileSystemArt extends StatelessWidget {
  const SnProfileSystemArt({this.height = 132, super.key});

  final double height;

  @override
  Widget build(BuildContext context) {
    return ExcludeSemantics(
      child: SizedBox(
        height: height,
        width: double.infinity,
        child: CustomPaint(painter: const _ProfileSystemArtPainter()),
      ),
    );
  }
}

class _ProfileSystemArtPainter extends CustomPainter {
  const _ProfileSystemArtPainter();

  @override
  void paint(Canvas canvas, Size size) {
    final cx = size.width / 2;
    final cy = size.height / 2;
    final s = math.min(size.width / 300, size.height / 132);

    canvas.drawCircle(
      Offset(cx - 40 * s, cy),
      52 * s,
      Paint()..color = SnColors.soft.withValues(alpha: 0.65),
    );
    canvas.drawCircle(
      Offset(cx + 46 * s, cy + 4 * s),
      46 * s,
      Paint()..color = SnColors.cream.withValues(alpha: 0.72),
    );

    final inkStroke = Paint()
      ..color = SnColors.ink.withValues(alpha: 0.7)
      ..style = PaintingStyle.stroke
      ..strokeWidth = 1.8 * s
      ..strokeCap = StrokeCap.round
      ..strokeJoin = StrokeJoin.round;
    final crimsonStroke = Paint()
      ..color = SnColors.primary
      ..style = PaintingStyle.stroke
      ..strokeWidth = 1.8 * s
      ..strokeCap = StrokeCap.round;

    // Connecting arc
    canvas.drawArc(
      Rect.fromCenter(
        center: Offset(cx, cy + 16 * s),
        width: 156 * s,
        height: 64 * s,
      ),
      math.pi,
      math.pi,
      false,
      Paint()
        ..color = SnColors.border
        ..style = PaintingStyle.stroke
        ..strokeWidth = 1.8 * s,
    );

    // Phone node (left)
    final phone = RRect.fromRectAndRadius(
      Rect.fromCenter(
        center: Offset(cx - 78 * s, cy + 12 * s),
        width: 28 * s,
        height: 44 * s,
      ),
      Radius.circular(6 * s),
    );
    canvas.drawRRect(phone, Paint()..color = SnColors.canvas);
    canvas.drawRRect(phone, inkStroke);
    canvas.drawCircle(Offset(cx - 78 * s, cy + 26 * s), 2.5 * s, crimsonStroke);

    // Local service hub (center)
    canvas.drawCircle(
      Offset(cx, cy - 16 * s),
      24 * s,
      Paint()..color = SnColors.canvas,
    );
    canvas.drawCircle(Offset(cx, cy - 16 * s), 24 * s, crimsonStroke);
    canvas.drawCircle(
      Offset(cx, cy - 16 * s),
      7 * s,
      Paint()..color = SnColors.primary,
    );

    // Scale + plate node (right)
    final scaleBase = RRect.fromRectAndRadius(
      Rect.fromCenter(
        center: Offset(cx + 78 * s, cy + 16 * s),
        width: 42 * s,
        height: 32 * s,
      ),
      Radius.circular(8 * s),
    );
    canvas.drawRRect(scaleBase, Paint()..color = SnColors.canvas);
    canvas.drawRRect(scaleBase, inkStroke);
    canvas.drawCircle(Offset(cx + 78 * s, cy + 14 * s), 9 * s, crimsonStroke);
  }

  @override
  bool shouldRepaint(covariant _ProfileSystemArtPainter oldDelegate) => false;
}

/// Restrained monoline empty-plate illustration for empty states.
class SnEmptyPlateArt extends StatelessWidget {
  const SnEmptyPlateArt({this.size = 82, super.key});

  final double size;

  @override
  Widget build(BuildContext context) {
    return Semantics(
      label: 'Empty plate line-art illustration',
      image: true,
      child: SizedBox.square(
        dimension: size,
        child: CustomPaint(painter: const _EmptyPlateArtPainter()),
      ),
    );
  }
}

class _EmptyPlateArtPainter extends CustomPainter {
  const _EmptyPlateArtPainter();

  @override
  void paint(Canvas canvas, Size size) {
    final s = size.shortestSide / 82.0;
    final center = Offset(size.width * 0.55, size.height * 0.5);
    canvas.drawCircle(center, 29 * s, Paint()..color = SnColors.warm);
    final line = Paint()
      ..color = SnColors.muted
      ..style = PaintingStyle.stroke
      ..strokeWidth = 1.6 * s
      ..strokeCap = StrokeCap.round;
    canvas.drawCircle(center, 29 * s, line);
    canvas.drawCircle(
      center,
      21 * s,
      Paint()
        ..color = SnColors.soft
        ..style = PaintingStyle.stroke
        ..strokeWidth = 1.5 * s,
    );
    _drawFork(canvas, Offset(12 * s, 23 * s), 36 * s, line);
  }

  @override
  bool shouldRepaint(covariant _EmptyPlateArtPainter oldDelegate) => false;
}

/// Schematic vector diagram for local network connection (Phone · Laptop · Scale + Camera).
class SnConnectDiagram extends StatelessWidget {
  const SnConnectDiagram({this.height = 72, super.key});

  final double height;

  @override
  Widget build(BuildContext context) {
    return Semantics(
      label: 'Phone connected to Smart Nutrition laptop, scale, and camera on local Wi-Fi',
      image: true,
      child: SizedBox(
        height: height,
        width: double.infinity,
        child: CustomPaint(painter: const _ConnectDiagramPainter()),
      ),
    );
  }
}

class _ConnectDiagramPainter extends CustomPainter {
  const _ConnectDiagramPainter();

  @override
  void paint(Canvas canvas, Size size) {
    final cy = size.height / 2;
    final leftX = size.width * 0.16;
    final midX = size.width * 0.5;
    final rightX = size.width * 0.84;

    final dashed = Paint()
      ..color = SnColors.border
      ..style = PaintingStyle.stroke
      ..strokeWidth = 1.6
      ..strokeCap = StrokeCap.round;
    for (var x = leftX + 24; x < midX - 24; x += 8) {
      canvas.drawLine(Offset(x, cy), Offset(x + 4, cy), dashed);
    }
    for (var x = midX + 24; x < rightX - 24; x += 8) {
      canvas.drawLine(Offset(x, cy), Offset(x + 4, cy), dashed);
    }

    final nodeFill = Paint()..color = SnColors.warm;
    final nodeBorder = Paint()
      ..color = SnColors.border
      ..style = PaintingStyle.stroke
      ..strokeWidth = 1.4;
    final iconPaint = Paint()
      ..color = SnColors.ink
      ..style = PaintingStyle.stroke
      ..strokeWidth = 1.6
      ..strokeCap = StrokeCap.round
      ..strokeJoin = StrokeJoin.round;

    for (final x in [leftX, midX, rightX]) {
      canvas.drawCircle(Offset(x, cy), 22, nodeFill);
      canvas.drawCircle(Offset(x, cy), 22, nodeBorder);
    }

    // Phone
    canvas.drawRRect(
      RRect.fromRectAndRadius(
        Rect.fromCenter(center: Offset(leftX, cy), width: 14, height: 22),
        const Radius.circular(3),
      ),
      iconPaint,
    );

    // Laptop
    canvas.drawRRect(
      RRect.fromRectAndRadius(
        Rect.fromCenter(center: Offset(midX, cy - 2), width: 20, height: 13),
        const Radius.circular(2),
      ),
      iconPaint,
    );
    canvas.drawLine(
      Offset(midX - 13, cy + 7),
      Offset(midX + 13, cy + 7),
      iconPaint,
    );

    // Scale + plate
    canvas.drawLine(
      Offset(rightX - 10, cy + 7),
      Offset(rightX + 10, cy + 7),
      iconPaint,
    );
    canvas.drawArc(
      Rect.fromCenter(center: Offset(rightX, cy - 1), width: 18, height: 12),
      0,
      math.pi,
      false,
      Paint()
        ..color = SnColors.primary
        ..style = PaintingStyle.stroke
        ..strokeWidth = 1.8
        ..strokeCap = StrokeCap.round,
    );
  }

  @override
  bool shouldRepaint(covariant _ConnectDiagramPainter oldDelegate) => false;
}
