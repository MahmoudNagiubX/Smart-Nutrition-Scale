import 'dart:math' as math;

import 'package:flutter/material.dart';

import 'design_tokens.dart';
import 'sn_artwork.dart';

part 'pantry_art.dart';

class FoodIllustrationDefinition {
  const FoodIllustrationDefinition({
    required this.foodId,
    required this.illustrationKey,
    required this.displayName,
    required this.preparationQualifier,
  });

  final String foodId;
  final String illustrationKey;
  final String displayName;
  final String? preparationQualifier;

  String get label => preparationQualifier == null
      ? displayName
      : '$displayName, $preparationQualifier';

  String get provenance => 'Original local vector; candidate illustration only';
}

const Map<String, FoodIllustrationDefinition> foodIllustrationRegistry = {
  'apple': FoodIllustrationDefinition(
    foodId: 'apple',
    illustrationKey: 'apple',
    displayName: 'Apple',
    preparationQualifier: null,
  ),
  'apple_raw': FoodIllustrationDefinition(
    foodId: 'apple_raw',
    illustrationKey: 'apple',
    displayName: 'Apple',
    preparationQualifier: 'raw',
  ),
  'banana_raw': FoodIllustrationDefinition(
    foodId: 'banana_raw',
    illustrationKey: 'banana',
    displayName: 'Banana',
    preparationQualifier: 'raw',
  ),
  'orange_raw': FoodIllustrationDefinition(
    foodId: 'orange_raw',
    illustrationKey: 'orange',
    displayName: 'Orange',
    preparationQualifier: 'raw',
  ),
  'strawberry_raw': FoodIllustrationDefinition(
    foodId: 'strawberry_raw',
    illustrationKey: 'strawberry',
    displayName: 'Strawberry',
    preparationQualifier: 'raw',
  ),
  'grapes': FoodIllustrationDefinition(
    foodId: 'grapes',
    illustrationKey: 'grapes',
    displayName: 'Grapes',
    preparationQualifier: null,
  ),
  'bread_white': FoodIllustrationDefinition(
    foodId: 'bread_white',
    illustrationKey: 'bread',
    displayName: 'White bread',
    preparationQualifier: null,
  ),
  'rice_cooked': FoodIllustrationDefinition(
    foodId: 'rice_cooked',
    illustrationKey: 'rice',
    displayName: 'Rice',
    preparationQualifier: 'cooked',
  ),
  'pasta_cooked': FoodIllustrationDefinition(
    foodId: 'pasta_cooked',
    illustrationKey: 'pasta',
    displayName: 'Pasta',
    preparationQualifier: 'cooked',
  ),
  'chicken_cooked': FoodIllustrationDefinition(
    foodId: 'chicken_cooked',
    illustrationKey: 'chicken',
    displayName: 'Chicken',
    preparationQualifier: 'cooked',
  ),
  'egg_boiled': FoodIllustrationDefinition(
    foodId: 'egg_boiled',
    illustrationKey: 'egg',
    displayName: 'Egg',
    preparationQualifier: 'boiled',
  ),
  'carrot_raw': FoodIllustrationDefinition(
    foodId: 'carrot_raw',
    illustrationKey: 'carrot',
    displayName: 'Carrot',
    preparationQualifier: 'raw',
  ),
  'cucumber_raw': FoodIllustrationDefinition(
    foodId: 'cucumber_raw',
    illustrationKey: 'cucumber',
    displayName: 'Cucumber',
    preparationQualifier: 'raw',
  ),
  'tomato_raw': FoodIllustrationDefinition(
    foodId: 'tomato_raw',
    illustrationKey: 'tomato',
    displayName: 'Tomato',
    preparationQualifier: 'raw',
  ),
  'potato_fried': FoodIllustrationDefinition(
    foodId: 'potato_fried',
    illustrationKey: 'fries',
    displayName: 'Potato',
    preparationQualifier: 'fried',
  ),
  'nuts_mixed': FoodIllustrationDefinition(
    foodId: 'nuts_mixed',
    illustrationKey: 'nuts',
    displayName: 'Mixed nuts',
    preparationQualifier: null,
  ),
  'chocolate_dark': FoodIllustrationDefinition(
    foodId: 'chocolate_dark',
    illustrationKey: 'chocolate',
    displayName: 'Dark chocolate',
    preparationQualifier: null,
  ),
  'biscuit_plain': FoodIllustrationDefinition(
    foodId: 'biscuit_plain',
    illustrationKey: 'biscuit',
    displayName: 'Plain biscuit',
    preparationQualifier: null,
  ),
  'chips_potato': FoodIllustrationDefinition(
    foodId: 'chips_potato',
    illustrationKey: 'chips',
    displayName: 'Potato chips',
    preparationQualifier: null,
  ),
};

FoodIllustrationDefinition? foodIllustrationFor(String foodId) {
  final exact = foodIllustrationRegistry[foodId];
  if (exact != null) return exact;
  final normalized = foodId.trim().toLowerCase();
  return foodIllustrationRegistry[normalized] ?? _datasetDefinition(normalized);
}

String foodDisplayName(String foodId) =>
    foodIllustrationFor(foodId)?.label ??
    foodId
        .split(RegExp(r'[_-]+'))
        .where((part) => part.isNotEmpty)
        .map((part) => '${part[0].toUpperCase()}${part.substring(1)}')
        .join(' ');

class SnFoodVector extends StatelessWidget {
  const SnFoodVector({required this.foodId, this.size = 44, super.key});

  final String foodId;
  final double size;

  @override
  Widget build(BuildContext context) {
    final definition = foodIllustrationFor(foodId);
    if (definition == null) {
      return Semantics(
        label: 'Unidentified food, needs review',
        image: true,
        child: SizedBox.square(
          dimension: size,
          child: DecoratedBox(
            decoration: BoxDecoration(
              color: SnColors.subtle,
              shape: BoxShape.circle,
              border: Border.all(color: SnColors.border),
            ),
            child: Icon(
              Icons.help_outline_rounded,
              size: size * 0.52,
              color: SnColors.muted,
            ),
          ),
        ),
      );
    }
    return Semantics(
      label: '${definition.label} illustration',
      image: true,
      child: SizedBox.square(
        dimension: size,
        child: DecoratedBox(
          decoration: BoxDecoration(
            color: SnColors.warm,
            shape: BoxShape.circle,
            border: Border.all(color: SnColors.border),
          ),
          child: CustomPaint(
            painter: _FoodVectorPainter(definition.illustrationKey),
          ),
        ),
      ),
    );
  }
}

class SnFoodPlate extends StatelessWidget {
  const SnFoodPlate({required this.ingredients, this.size = 232, super.key});

  final Map<String, double> ingredients;
  final double size;

  @override
  Widget build(BuildContext context) {
    final foods =
        ingredients.entries
            .where((entry) => entry.value > 0)
            .toList(growable: false)
          ..sort((left, right) => left.key.compareTo(right.key));
    final shown = foods.take(8).toList(growable: false);
    final overflowCount = foods.length - shown.length;
    final labels = foods.map((entry) => foodDisplayName(entry.key)).join(', ');
    final reduceMotion = MediaQuery.maybeDisableAnimationsOf(context) ?? false;

    return Semantics(
      label: foods.isEmpty
          ? 'Empty plate illustration'
          : 'Illustrated plate with $labels. Placement does not represent measured portions.',
      image: true,
      child: SizedBox.square(
        dimension: size,
        child: Stack(
          alignment: Alignment.center,
          children: [
            CustomPaint(
              size: Size.square(size),
              painter: const _PlateSurfacePainter(),
            ),
            if (shown.isEmpty)
              SnEmptyPlateArt(size: size * 0.36)
            else
              SizedBox.square(
                dimension: size,
                child: AnimatedSwitcher(
                  duration: reduceMotion ? Duration.zero : SnDuration.tab,
                  switchInCurve: SnCurve.ease,
                  switchOutCurve: SnCurve.ease,
                  child: _buildPlateComposition(
                    context,
                    shown: shown,
                    overflowCount: overflowCount,
                  ),
                ),
              ),
          ],
        ),
      ),
    );
  }

  Widget _buildPlateComposition(
    BuildContext context, {
    required List<MapEntry<String, double>> shown,
    required int overflowCount,
  }) {
    final count = shown.length;
    final key = ValueKey(shown.map((e) => e.key).join(','));

    if (count == 1) {
      final entry = shown.first;
      final iconSize = size * 0.36;
      return Center(key: key, child: _plateToken(entry, iconSize));
    }

    if (count == 2) {
      final iconSize = size * 0.28;
      return Center(
        key: key,
        child: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            _plateToken(shown[0], iconSize),
            SizedBox(width: size * 0.045),
            _plateToken(shown[1], iconSize),
          ],
        ),
      );
    }

    if (count <= 6 && overflowCount == 0) {
      final iconSize = count <= 4 ? size * 0.24 : size * 0.205;
      final orbitRadius = size * (count <= 4 ? 0.195 : 0.22);
      final center = size / 2;
      return Stack(
        key: key,
        children: [
          for (var i = 0; i < count; i++)
            Positioned(
              left:
                  center +
                  orbitRadius *
                      math.cos(-math.pi / 2 + (2 * math.pi * i / count)) -
                  iconSize / 2,
              top:
                  center +
                  orbitRadius *
                      math.sin(-math.pi / 2 + (2 * math.pi * i / count)) -
                  iconSize / 2,
              child: _plateToken(shown[i], iconSize),
            ),
        ],
      );
    }

    final iconSize = size >= 180 ? size * 0.18 : size * 0.19;
    return Center(
      key: key,
      child: SizedBox(
        width: size * 0.72,
        height: size * 0.72,
        child: Center(
          child: Wrap(
            alignment: WrapAlignment.center,
            crossAxisAlignment: WrapCrossAlignment.center,
            spacing: size >= 180 ? 6 : 3,
            runSpacing: size >= 180 ? 6 : 3,
            children: [
              for (final entry in shown) _plateToken(entry, iconSize),
              if (overflowCount > 0)
                SizedBox.square(
                  dimension: iconSize,
                  child: DecoratedBox(
                    decoration: BoxDecoration(
                      color: SnColors.soft,
                      shape: BoxShape.circle,
                      border: Border.all(
                        color: SnColors.primary.withValues(alpha: 0.22),
                      ),
                    ),
                    child: Center(
                      child: Text(
                        '+$overflowCount',
                        style: const TextStyle(
                          color: SnColors.pressed,
                          fontSize: 12,
                          fontWeight: FontWeight.w800,
                        ),
                      ),
                    ),
                  ),
                ),
            ],
          ),
        ),
      ),
    );
  }

  Widget _plateToken(
    MapEntry<String, double> entry,
    double iconSize,
  ) => Tooltip(
    message:
        '${foodDisplayName(entry.key)} · ${entry.value.toStringAsFixed(1)} g',
    child: SnFoodVector(
      key: ValueKey('plate-food-${entry.key}'),
      foodId: entry.key,
      size: iconSize,
    ),
  );
}

class _PlateSurfacePainter extends CustomPainter {
  const _PlateSurfacePainter();

  @override
  void paint(Canvas canvas, Size size) {
    final center = Offset(size.width / 2, size.height / 2);
    final scale = size.shortestSide / 232;
    // Soft warm ceramic halo
    canvas.drawCircle(
      center,
      112 * scale,
      Paint()..color = SnColors.cream.withValues(alpha: 0.55),
    );
    // Crisp white plate disc
    canvas.drawCircle(center, 104 * scale, Paint()..color = SnColors.canvas);
    canvas.drawCircle(
      center,
      104 * scale,
      Paint()
        ..color = SnColors.border
        ..style = PaintingStyle.stroke
        ..strokeWidth = 1.6 * scale,
    );
    // Inner editorial rim
    canvas.drawCircle(
      center,
      86 * scale,
      Paint()
        ..color = SnColors.soft
        ..style = PaintingStyle.stroke
        ..strokeWidth = 1.4 * scale,
    );
    // Subtle 12-hour plate rim ticks for precision editorial feel
    final tickPaint = Paint()
      ..color = SnColors.border.withValues(alpha: 0.85)
      ..strokeWidth = 1.2 * scale
      ..strokeCap = StrokeCap.round;
    for (var i = 0; i < 12; i++) {
      final angle = i * math.pi / 6;
      final r1 = 91 * scale;
      final r2 = 96 * scale;
      canvas.drawLine(
        center + Offset(math.cos(angle) * r1, math.sin(angle) * r1),
        center + Offset(math.cos(angle) * r2, math.sin(angle) * r2),
        tickPaint,
      );
    }
  }

  @override
  bool shouldRepaint(covariant _PlateSurfacePainter oldDelegate) => false;
}

class _FoodVectorPainter extends CustomPainter {
  const _FoodVectorPainter(this.illustrationKey);

  final String illustrationKey;

  @override
  void paint(Canvas canvas, Size size) {
    canvas.save();
    canvas.scale(size.width / 48, size.height / 48);
    final outline = Paint()
      ..color = SnColors.ink.withValues(alpha: 0.28)
      ..style = PaintingStyle.stroke
      ..strokeWidth = 1.5
      ..strokeJoin = StrokeJoin.round
      ..strokeCap = StrokeCap.round
      ..isAntiAlias = true;

    void shape(Path path, Color color) {
      canvas.drawPath(
        path,
        Paint()
          ..color = color
          ..isAntiAlias = true,
      );
      canvas.drawPath(path, outline);
    }

    void line(Offset start, Offset end, Color color, {double width = 1.4}) {
      canvas.drawLine(
        start,
        end,
        Paint()
          ..color = color
          ..strokeWidth = width
          ..strokeCap = StrokeCap.round,
      );
    }

    void ellipse(Rect rect, Color color) {
      canvas.drawOval(
        rect,
        Paint()
          ..color = color
          ..isAntiAlias = true,
      );
      canvas.drawOval(rect, outline);
    }

    final segments = illustrationKey.split('|');
    switch (segments.first) {
      case 'apple':
        final body = Path()
          ..moveTo(24, 13)
          ..cubicTo(17, 8, 8, 14, 9, 25)
          ..cubicTo(10, 36, 18, 42, 24, 38)
          ..cubicTo(31, 42, 39, 35, 40, 25)
          ..cubicTo(41, 14, 31, 8, 24, 13)
          ..close();
        shape(body, const Color(0xFFD94B48));
        line(
          const Offset(24, 13),
          const Offset(26, 7),
          const Color(0xFF70513A),
        );
        final leaf = Path()
          ..moveTo(26, 10)
          ..cubicTo(31, 5, 36, 7, 35, 11)
          ..cubicTo(32, 13, 28, 12, 26, 10)
          ..close();
        shape(leaf, const Color(0xFF628458));
      case 'banana':
        final banana = Path()
          ..moveTo(8, 18)
          ..cubicTo(15, 27, 28, 33, 39, 14)
          ..cubicTo(38, 27, 29, 39, 18, 35)
          ..cubicTo(12, 33, 8, 27, 8, 18)
          ..close();
        shape(banana, const Color(0xFFF0C548));
        line(
          const Offset(12, 22),
          const Offset(20, 29),
          const Color(0xFFFFE38A),
        );
        line(
          const Offset(37, 14),
          const Offset(41, 11),
          const Color(0xFF70513A),
        );
      case 'orange':
        ellipse(const Rect.fromLTWH(9, 10, 30, 30), const Color(0xFFF39A36));
        for (final point in const [
          Offset(18, 19),
          Offset(29, 17),
          Offset(24, 28),
          Offset(33, 31),
        ]) {
          canvas.drawCircle(
            point,
            0.8,
            Paint()..color = const Color(0xFFFFD18D),
          );
        }
        line(
          const Offset(24, 11),
          const Offset(25, 8),
          const Color(0xFF70513A),
        );
        canvas.drawOval(
          const Rect.fromLTWH(25, 7, 9, 4),
          Paint()..color = const Color(0xFF668656),
        );
      case 'strawberry':
        final berry = Path()
          ..moveTo(10, 15)
          ..cubicTo(13, 9, 20, 10, 24, 14)
          ..cubicTo(30, 9, 37, 11, 39, 16)
          ..cubicTo(39, 24, 31, 34, 24, 41)
          ..cubicTo(17, 34, 9, 24, 10, 15)
          ..close();
        shape(berry, const Color(0xFFD94B48));
        final leaves = Path()
          ..moveTo(12, 15)
          ..lineTo(8, 10)
          ..lineTo(18, 12)
          ..lineTo(22, 8)
          ..lineTo(25, 13)
          ..lineTo(32, 9)
          ..lineTo(33, 15)
          ..close();
        shape(leaves, const Color(0xFF668656));
        for (final point in const [
          Offset(17, 20),
          Offset(27, 19),
          Offset(22, 27),
          Offset(31, 27),
          Offset(18, 31),
          Offset(25, 35),
        ]) {
          canvas.drawCircle(
            point,
            0.8,
            Paint()..color = const Color(0xFFFFE4A2),
          );
        }
      case 'grapes':
        for (final point in const [
          Offset(17, 18),
          Offset(25, 16),
          Offset(32, 20),
          Offset(14, 26),
          Offset(22, 25),
          Offset(30, 28),
          Offset(19, 33),
          Offset(26, 35),
        ]) {
          ellipse(
            Rect.fromCircle(center: point, radius: 5),
            const Color(0xFF775483),
          );
        }
        line(
          const Offset(25, 13),
          const Offset(28, 7),
          const Color(0xFF70513A),
        );
        final leaf = Path()
          ..moveTo(27, 12)
          ..lineTo(34, 7)
          ..lineTo(36, 13)
          ..lineTo(30, 15)
          ..close();
        shape(leaf, const Color(0xFF668656));
      case 'bread':
        final crust = RRect.fromRectAndRadius(
          const Rect.fromLTWH(8, 9, 32, 32),
          const Radius.circular(11),
        );
        canvas.drawRRect(crust, Paint()..color = const Color(0xFFB77D4C));
        canvas.drawRRect(crust, outline);
        final crumb = RRect.fromRectAndRadius(
          const Rect.fromLTWH(12, 14, 24, 23),
          const Radius.circular(8),
        );
        canvas.drawRRect(crumb, Paint()..color = const Color(0xFFF6DBA5));
        canvas.drawRRect(crumb, outline);
      case 'rice':
        ellipse(const Rect.fromLTWH(9, 13, 30, 22), const Color(0xFFF4DAA7));
        final grains = [
          const Offset(14, 19),
          const Offset(20, 16),
          const Offset(27, 18),
          const Offset(33, 20),
          const Offset(17, 24),
          const Offset(24, 23),
          const Offset(30, 26),
          const Offset(21, 29),
          const Offset(27, 31),
        ];
        for (final point in grains) {
          canvas.drawOval(
            Rect.fromCenter(center: point, width: 5, height: 2.8),
            Paint()..color = const Color(0xFFFFFDF6),
          );
        }
        final bowl = Path()
          ..moveTo(7, 25)
          ..quadraticBezierTo(24, 31, 41, 25)
          ..quadraticBezierTo(36, 45, 17, 39)
          ..quadraticBezierTo(10, 36, 7, 25)
          ..close();
        shape(bowl, const Color(0xFF71ADA9));
        line(
          const Offset(15, 31),
          const Offset(21, 35),
          const Color(0xFFFFFDF6),
        );
      case 'pasta':
        for (var index = 0; index < 5; index++) {
          final x = 13.0 + index * 5;
          final noodle = Path()
            ..moveTo(x, 30)
            ..cubicTo(x - 5, 25, x + 5, 22, x, 17)
            ..cubicTo(x - 4, 13, x + 5, 12, x + 3, 9);
          canvas.drawPath(
            noodle,
            Paint()
              ..color = const Color(0xFFE7B84E)
              ..style = PaintingStyle.stroke
              ..strokeWidth = 3
              ..strokeCap = StrokeCap.round,
          );
        }
        final plate = Path()
          ..moveTo(8, 31)
          ..quadraticBezierTo(24, 44, 40, 31)
          ..lineTo(37, 36)
          ..quadraticBezierTo(24, 44, 11, 36)
          ..close();
        shape(plate, const Color(0xFFD9E1E0));
      case 'chicken':
        canvas.save();
        canvas.translate(24, 24);
        canvas.rotate(-0.55);
        final meat = RRect.fromRectAndRadius(
          const Rect.fromLTWH(-8, -13, 16, 25),
          const Radius.circular(8),
        );
        canvas.drawRRect(meat, Paint()..color = const Color(0xFFD79B68));
        canvas.drawRRect(meat, outline);
        line(
          const Offset(0, 11),
          const Offset(0, 17),
          const Color(0xFF70513A),
          width: 3,
        );
        ellipse(const Rect.fromLTWH(-5, 15, 5, 5), const Color(0xFFFFF1D3));
        ellipse(const Rect.fromLTWH(0, 15, 5, 5), const Color(0xFFFFF1D3));
        canvas.restore();
      case 'egg':
        ellipse(const Rect.fromLTWH(12, 7, 24, 34), const Color(0xFFFFFEF7));
        canvas.drawCircle(
          const Offset(24, 25),
          7,
          Paint()..color = const Color(0xFFE9B94B),
        );
        canvas.drawCircle(
          const Offset(24, 25),
          7,
          Paint()
            ..color = SnColors.ink.withValues(alpha: 0.2)
            ..style = PaintingStyle.stroke
            ..strokeWidth = 1,
        );
      case 'carrot':
        final root = Path()
          ..moveTo(12, 17)
          ..quadraticBezierTo(24, 12, 37, 16)
          ..quadraticBezierTo(33, 31, 23, 41)
          ..quadraticBezierTo(18, 32, 12, 17)
          ..close();
        shape(root, const Color(0xFFE9873D));
        for (final y in const [22.0, 28.0, 34.0]) {
          line(Offset(18, y), Offset(22, y + 2), const Color(0xFFF7BB6D));
        }
        for (var i = 0; i < 3; i++) {
          final offset = i.toDouble();
          final leaf = Path()
            ..moveTo(23, 17)
            ..quadraticBezierTo(15 + offset * 5, 9 - offset, 13 + offset * 8, 6)
            ..quadraticBezierTo(18 + offset * 2, 13, 23, 17)
            ..close();
          shape(leaf, const Color(0xFF668656));
        }
      case 'cucumber':
        final cucumber = RRect.fromRectAndRadius(
          const Rect.fromLTWH(11, 8, 26, 32),
          const Radius.circular(13),
        );
        canvas.drawRRect(cucumber, Paint()..color = const Color(0xFF619264));
        canvas.drawRRect(cucumber, outline);
        canvas.drawOval(
          const Rect.fromLTWH(14, 11, 20, 5),
          Paint()..color = const Color(0xFFB7D39A),
        );
        for (final point in const [
          Offset(18, 22),
          Offset(26, 24),
          Offset(21, 32),
          Offset(30, 33),
        ]) {
          canvas.drawCircle(point, 1, Paint()..color = const Color(0xFFC9D99C));
        }
      case 'tomato':
        final tomato = Path()
          ..moveTo(24, 12)
          ..cubicTo(35, 8, 41, 17, 39, 26)
          ..cubicTo(38, 37, 29, 41, 24, 38)
          ..cubicTo(17, 42, 9, 35, 9, 26)
          ..cubicTo(7, 17, 14, 9, 24, 12)
          ..close();
        shape(tomato, const Color(0xFFD84B42));
        final calyx = Path()
          ..moveTo(24, 19)
          ..lineTo(20, 13)
          ..lineTo(25, 15)
          ..lineTo(29, 11)
          ..lineTo(28, 17)
          ..lineTo(35, 17)
          ..lineTo(29, 21)
          ..lineTo(24, 19)
          ..close();
        shape(calyx, const Color(0xFF668656));
      case 'fries':
        final carton = Path()
          ..moveTo(12, 22)
          ..lineTo(36, 22)
          ..lineTo(32, 40)
          ..lineTo(16, 40)
          ..close();
        shape(carton, const Color(0xFFD94B48));
        for (var i = 0; i < 5; i++) {
          final x = 12.0 + i * 5;
          final fry = RRect.fromRectAndRadius(
            Rect.fromLTWH(x, 9 + (i.isOdd ? 2 : 0), 5, 20),
            const Radius.circular(2),
          );
          canvas.drawRRect(fry, Paint()..color = const Color(0xFFF0C548));
          canvas.drawRRect(fry, outline);
        }
      case 'nuts':
        ellipse(const Rect.fromLTWH(9, 16, 15, 21), const Color(0xFFB87D4D));
        ellipse(const Rect.fromLTWH(21, 10, 17, 21), const Color(0xFFE1B96D));
        ellipse(const Rect.fromLTWH(22, 25, 15, 15), const Color(0xFF9F6745));
        line(
          const Offset(15, 18),
          const Offset(18, 32),
          const Color(0xFF84563F),
        );
      case 'chocolate':
        final bar = RRect.fromRectAndRadius(
          const Rect.fromLTWH(8, 10, 32, 29),
          const Radius.circular(5),
        );
        canvas.drawRRect(bar, Paint()..color = const Color(0xFF765044));
        canvas.drawRRect(bar, outline);
        for (final x in const [19.0, 29.0]) {
          line(Offset(x, 12), Offset(x, 37), const Color(0xFFB2876D));
        }
        line(
          const Offset(10, 24),
          const Offset(38, 24),
          const Color(0xFFB2876D),
        );
      case 'biscuit':
        final biscuit = RRect.fromRectAndRadius(
          const Rect.fromLTWH(9, 12, 30, 25),
          const Radius.circular(8),
        );
        canvas.drawRRect(biscuit, Paint()..color = const Color(0xFFD9AE73));
        canvas.drawRRect(biscuit, outline);
        for (final point in const [
          Offset(17, 20),
          Offset(25, 18),
          Offset(32, 21),
          Offset(19, 29),
          Offset(29, 30),
        ]) {
          canvas.drawCircle(point, 1, Paint()..color = const Color(0xFF9A704A));
        }
      case 'chips':
        final colors = [
          const Color(0xFFE5B34D),
          const Color(0xFFF1CB69),
          const Color(0xFFD89E39),
        ];
        for (var i = 0; i < 3; i++) {
          final offset = i.toDouble();
          final x = 8.0 + offset * 11;
          final chip = Path()
            ..moveTo(x, 34 - offset * 3)
            ..quadraticBezierTo(x + 3, 19 - offset, x + 10, 11 + offset * 3)
            ..quadraticBezierTo(x + 15, 23 + offset, x + 12, 37 - offset * 2)
            ..quadraticBezierTo(x + 5, 40 - offset, x, 34 - offset * 3)
            ..close();
          shape(chip, colors[i]);
        }
      default:
        _paintPantry(canvas, segments.first, segments.last);
    }
    canvas.restore();
  }

  @override
  bool shouldRepaint(covariant _FoodVectorPainter oldDelegate) =>
      oldDelegate.illustrationKey != illustrationKey;
}
