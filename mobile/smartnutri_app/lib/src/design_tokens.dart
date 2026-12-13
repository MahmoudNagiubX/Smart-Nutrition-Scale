import 'package:flutter/material.dart';

abstract final class SnColors {
  static const primary = Color(0xFFC71932);
  static const pressed = Color(0xFFA80E26);
  static const vivid = Color(0xFFEE0039);
  static const wine = Color(0xFF54091B);
  static const soft = Color(0xFFFCE8EB);
  static const faint = Color(0xFFFFF3F3);

  static const canvas = Color(0xFFFFFFFF);
  static const warm = Color(0xFFFFFBF4);
  static const cream = Color(0xFFFCEBDC);
  static const subtle = Color(0xFFF6F5F5);
  static const border = Color(0xFFE9E5E6);

  static const ink = Color(0xFF20212B);
  static const secondary = Color(0xFF63636F);
  static const muted = Color(0xFF6F6D7A);

  static const protein = Color(0xFF496587);
  static const carbs = Color(0xFFA96727);
  static const fat = Color(0xFF795779);

  static const success = Color(0xFF365F4F);
  static const successBackground = Color(0xFFE8F1EB);
  static const warning = Color(0xFF8A5119);
  static const warningBackground = Color(0xFFFFF4E5);
  static const error = Color(0xFF9D1730);
  static const errorBackground = Color(0xFFFFF3F3);
  static const info = Color(0xFF536579);
  static const infoBackground = Color(0xFFEFF2F4);
}

abstract final class SnSpace {
  static const xs = 4.0;
  static const sm = 8.0;
  static const md = 12.0;
  static const lg = 16.0;
  static const page = 20.0;
  static const xl = 24.0;
  static const xxl = 32.0;
  static const xxxl = 40.0;
  static const huge = 48.0;
}

abstract final class SnRadius {
  static const field = 14.0;
  static const card = 20.0;
  static const hero = 28.0;
  static const sheet = 32.0;
  static const pill = 999.0;
}

abstract final class SnDuration {
  static const press = Duration(milliseconds: 120);
  static const weightDigits = Duration(milliseconds: 150);
  static const tab = Duration(milliseconds: 200);
  static const screen = Duration(milliseconds: 260);
  static const sheet = Duration(milliseconds: 280);
  static const resultReveal = Duration(milliseconds: 380);
  static const saveCheck = Duration(milliseconds: 420);
  static const ring = Duration(milliseconds: 560);
  static const halo = Duration(milliseconds: 1900);
}

abstract final class SnCurve {
  static const ease = Cubic(0.2, 0.8, 0.2, 1.0);
  static const ring = Curves.easeOutCubic;
}

abstract final class SnText {
  static const tabular = [FontFeature.tabularFigures()];
  static const fontFamily = 'sans-serif-rounded';
  static const fontFallback = ['Roboto', 'sans-serif'];

  static TextStyle heroMetric(BuildContext context, {Color? color}) =>
      (Theme.of(context).textTheme.displaySmall ?? const TextStyle()).copyWith(
        fontSize: 52,
        height: 1.08,
        fontWeight: FontWeight.w800,
        letterSpacing: -1.6,
        color: color ?? SnColors.ink,
        fontFeatures: tabular,
      );

  static TextStyle metric(BuildContext context, {Color? color}) =>
      (Theme.of(context).textTheme.headlineSmall ?? const TextStyle()).copyWith(
        fontSize: 32,
        height: 1.15,
        fontWeight: FontWeight.w800,
        letterSpacing: -0.9,
        color: color ?? SnColors.ink,
        fontFeatures: tabular,
      );

  static TextStyle eyebrow(BuildContext context, {Color? color}) => TextStyle(
    color: color ?? SnColors.pressed,
    fontSize: 11.5,
    fontWeight: FontWeight.w800,
    letterSpacing: 1.2,
    height: 1.2,
  );
}
