import 'dart:math' as math;

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import 'design_tokens.dart';
import 'sn_plate_mark.dart';

enum SnTone { info, warning, error, success, neutral }

class SnCard extends StatelessWidget {
  const SnCard({
    required this.child,
    this.padding = const EdgeInsets.all(SnSpace.lg),
    this.color = SnColors.canvas,
    this.radius = SnRadius.card,
    this.borderColor = SnColors.border,
    this.elevated = false,
    super.key,
  });

  final Widget child;
  final EdgeInsetsGeometry padding;
  final Color color;
  final double radius;
  final Color? borderColor;
  final bool elevated;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: padding,
      decoration: BoxDecoration(
        color: color,
        borderRadius: BorderRadius.circular(radius),
        border: elevated || borderColor == null
            ? null
            : Border.all(color: borderColor!),
        boxShadow: elevated
            ? [
                BoxShadow(
                  color: SnColors.ink.withValues(alpha: 0.07),
                  blurRadius: 20,
                  offset: const Offset(0, 6),
                ),
              ]
            : null,
      ),
      child: child,
    );
  }
}

class SnDemoBadge extends StatelessWidget {
  const SnDemoBadge({this.label = 'Demo data', super.key});

  final String label;

  @override
  Widget build(BuildContext context) {
    return CustomPaint(
      painter: const _DashedPillPainter(color: SnColors.muted),
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
        child: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            const Icon(
              Icons.science_outlined,
              size: 13,
              color: SnColors.secondary,
            ),
            const SizedBox(width: 5),
            Text(
              label,
              style: const TextStyle(
                color: SnColors.secondary,
                fontSize: 11,
                fontWeight: FontWeight.w700,
                letterSpacing: 0.2,
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _DashedPillPainter extends CustomPainter {
  const _DashedPillPainter({required this.color});

  final Color color;

  @override
  void paint(Canvas canvas, Size size) {
    final rrect = RRect.fromRectAndRadius(
      Offset.zero & size,
      const Radius.circular(SnRadius.pill),
    );
    final path = Path()..addRRect(rrect);
    final paint = Paint()
      ..color = color
      ..style = PaintingStyle.stroke
      ..strokeWidth = 1.2;
    const dash = 4.0;
    const gap = 3.0;
    for (final metric in path.computeMetrics()) {
      var distance = 0.0;
      while (distance < metric.length) {
        final end = math.min(distance + dash, metric.length);
        canvas.drawPath(metric.extractPath(distance, end), paint);
        distance += dash + gap;
      }
    }
  }

  @override
  bool shouldRepaint(covariant _DashedPillPainter oldDelegate) =>
      oldDelegate.color != color;
}

class SnStatusBadge extends StatelessWidget {
  const SnStatusBadge({
    required this.label,
    this.tone = SnTone.neutral,
    this.icon,
    super.key,
  });

  final String label;
  final SnTone tone;
  final IconData? icon;

  @override
  Widget build(BuildContext context) {
    final (bg, fg) = switch (tone) {
      SnTone.info => (SnColors.infoBackground, SnColors.info),
      SnTone.warning => (SnColors.warningBackground, SnColors.warning),
      SnTone.error => (SnColors.errorBackground, SnColors.error),
      SnTone.success => (SnColors.successBackground, SnColors.success),
      SnTone.neutral => (SnColors.subtle, SnColors.secondary),
    };
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
      decoration: BoxDecoration(
        color: bg,
        borderRadius: BorderRadius.circular(SnRadius.pill),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          if (icon != null) ...[
            Icon(icon, size: 13, color: fg),
            const SizedBox(width: 5),
          ],
          Flexible(
            child: Text(
              label,
              maxLines: 1,
              overflow: TextOverflow.ellipsis,
              style: TextStyle(
                color: fg,
                fontSize: 11,
                fontWeight: FontWeight.w700,
                letterSpacing: 0.25,
              ),
            ),
          ),
        ],
      ),
    );
  }
}

class SnStateBlock extends StatelessWidget {
  const SnStateBlock({
    required this.icon,
    this.iconWidget,
    required this.title,
    required this.body,
    this.tone = SnTone.neutral,
    this.actionLabel,
    this.onAction,
    this.actionKey,
    super.key,
  });

  final IconData icon;
  final Widget? iconWidget;
  final String title;
  final String body;
  final SnTone tone;
  final String? actionLabel;
  final VoidCallback? onAction;
  final Key? actionKey;

  @override
  Widget build(BuildContext context) {
    final (bg, fg, border) = switch (tone) {
      SnTone.info => (
        SnColors.infoBackground,
        SnColors.info,
        SnColors.infoBackground,
      ),
      SnTone.warning => (
        SnColors.warningBackground,
        SnColors.warning,
        SnColors.warningBackground,
      ),
      SnTone.error => (
        SnColors.errorBackground,
        SnColors.error,
        SnColors.border,
      ),
      SnTone.success => (
        SnColors.successBackground,
        SnColors.success,
        SnColors.successBackground,
      ),
      SnTone.neutral => (SnColors.subtle, SnColors.ink, SnColors.border),
    };

    return Container(
      padding: const EdgeInsets.all(SnSpace.lg),
      decoration: BoxDecoration(
        color: bg,
        borderRadius: BorderRadius.circular(SnRadius.card),
        border: Border.all(color: border),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Container(
                width: 36,
                height: 36,
                decoration: BoxDecoration(
                  color: SnColors.canvas.withValues(alpha: 0.75),
                  borderRadius: BorderRadius.circular(11),
                ),
                child: iconWidget ?? Icon(icon, size: 19, color: fg),
              ),
              const SizedBox(width: SnSpace.md),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      title,
                      style: Theme.of(context).textTheme.titleMedium
                          ?.copyWith(color: fg),
                    ),
                    const SizedBox(height: SnSpace.xs),
                    Text(
                      body,
                      style: Theme.of(context).textTheme.bodyMedium?.copyWith(
                        color: tone == SnTone.neutral
                            ? SnColors.secondary
                            : fg.withValues(alpha: 0.9),
                      ),
                    ),
                  ],
                ),
              ),
            ],
          ),
          if (actionLabel != null && onAction != null) ...[
            const SizedBox(height: SnSpace.md),
            Align(
              alignment: Alignment.centerLeft,
              child: OutlinedButton(
                key: actionKey,
                onPressed: onAction,
                style: OutlinedButton.styleFrom(
                  minimumSize: const Size(0, 48),
                  backgroundColor: SnColors.canvas,
                  side: BorderSide(color: fg.withValues(alpha: 0.3)),
                  foregroundColor: fg,
                ),
                child: Text(actionLabel!),
              ),
            ),
          ],
        ],
      ),
    );
  }
}

class SnPlateRing extends StatelessWidget {
  const SnPlateRing({
    required this.progress,
    required this.hasTarget,
    this.size = 136,
    this.center,
    this.bottomPill,
    super.key,
  });

  final double progress;
  final bool hasTarget;
  final double size;
  final Widget? center;
  final Widget? bottomPill;

  @override
  Widget build(BuildContext context) {
    final reduceMotion = MediaQuery.maybeDisableAnimationsOf(context) ?? false;
    final clamped = hasTarget ? progress.clamp(0.0, 1.0) : 0.0;

    return TweenAnimationBuilder<double>(
      tween: Tween<double>(end: clamped),
      duration: reduceMotion ? Duration.zero : SnDuration.ring,
      curve: SnCurve.ring,
      builder: (context, animatedProgress, _) {
        return SizedBox(
          width: size,
          height: size,
          child: Stack(
            alignment: Alignment.center,
            children: [
              CustomPaint(
                size: Size.square(size),
                painter: _SnPlateRingPainter(
                  progress: animatedProgress,
                  hasTarget: hasTarget,
                ),
              ),
              if (center != null)
                Padding(padding: EdgeInsets.all(size * 0.16), child: center)
              else
                SnPlateMark(
                  size: size * 0.28,
                  color: hasTarget ? SnColors.primary : SnColors.muted,
                ),
              if (bottomPill != null) Positioned(bottom: 0, child: bottomPill!),
            ],
          ),
        );
      },
    );
  }
}

class _SnPlateRingPainter extends CustomPainter {
  const _SnPlateRingPainter({required this.progress, required this.hasTarget});

  final double progress;
  final bool hasTarget;

  @override
  void paint(Canvas canvas, Size size) {
    final scale = size.shortestSide / 240.0;
    final trackWidth = math.max(3.0, 4.0 * scale);
    final activeWidth = math.max(8.0, 16.0 * scale);
    final inset = activeWidth / 2 + 2;
    final rect = Rect.fromLTWH(
      inset,
      inset,
      size.width - inset * 2,
      size.height - inset * 2,
    );
    // 320-degree open arc with 40-degree gap at the bottom (90 deg = pi/2).
    const startAngle = math.pi / 2 + (20 * math.pi / 180);
    const sweepTotal = 320 * math.pi / 180;

    if (!hasTarget) {
      final path = Path()..addArc(rect, startAngle, sweepTotal);
      final dotPaint = Paint()
        ..color = SnColors.border
        ..style = PaintingStyle.stroke
        ..strokeWidth = trackWidth
        ..strokeCap = StrokeCap.round;
      const dash = 4.0;
      const gap = 8.0;
      for (final metric in path.computeMetrics()) {
        var distance = 0.0;
        while (distance < metric.length) {
          final end = math.min(distance + dash, metric.length);
          canvas.drawPath(metric.extractPath(distance, end), dotPaint);
          distance += dash + gap;
        }
      }
      return;
    }

    canvas.drawArc(
      rect,
      startAngle,
      sweepTotal,
      false,
      Paint()
        ..color = SnColors.soft
        ..style = PaintingStyle.stroke
        ..strokeWidth = trackWidth
        ..strokeCap = StrokeCap.round,
    );

    if (progress > 0.002) {
      canvas.drawArc(
        rect,
        startAngle,
        sweepTotal * progress,
        false,
        Paint()
          ..color = SnColors.primary
          ..style = PaintingStyle.stroke
          ..strokeWidth = activeWidth
          ..strokeCap = StrokeCap.round,
      );
    }
  }

  @override
  bool shouldRepaint(covariant _SnPlateRingPainter oldDelegate) =>
      oldDelegate.progress != progress || oldDelegate.hasTarget != hasTarget;
}

class SnScanHalo extends StatefulWidget {
  const SnScanHalo({
    required this.active,
    required this.child,
    this.size = 248,
    super.key,
  });

  final bool active;
  final Widget child;
  final double size;

  @override
  State<SnScanHalo> createState() => _SnScanHaloState();
}

class _SnScanHaloState extends State<SnScanHalo>
    with SingleTickerProviderStateMixin {
  late final AnimationController _controller;

  @override
  void initState() {
    super.initState();
    _controller = AnimationController(vsync: this, duration: SnDuration.halo);
  }

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    _syncAnimation();
  }

  @override
  void didUpdateWidget(covariant SnScanHalo oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.active != widget.active) {
      _syncAnimation();
    }
  }

  void _syncAnimation() {
    final reduceMotion = MediaQuery.maybeDisableAnimationsOf(context) ?? false;
    if (widget.active && !reduceMotion) {
      if (!_controller.isAnimating) {
        _controller.repeat(reverse: true);
      }
    } else {
      _controller.stop();
      _controller.value = 0;
    }
  }

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return AnimatedBuilder(
      animation: _controller,
      builder: (context, child) {
        final t = Curves.easeInOutSine.transform(_controller.value);
        final scale = widget.active ? 1.0 + 0.04 * t : 1.0;
        return SizedBox.square(
          dimension: widget.size,
          child: Stack(
            alignment: Alignment.center,
            children: [
              Transform.scale(
                scale: scale,
                child: CustomPaint(
                  size: Size.square(widget.size),
                  painter: _ScanBracketsPainter(
                    active: widget.active,
                    pulse: t,
                  ),
                ),
              ),
              child!,
            ],
          ),
        );
      },
      child: widget.child,
    );
  }
}

class _ScanBracketsPainter extends CustomPainter {
  const _ScanBracketsPainter({required this.active, required this.pulse});

  final bool active;
  final double pulse;

  @override
  void paint(Canvas canvas, Size size) {
    final color = active
        ? SnColors.primary.withValues(alpha: 0.55 + 0.35 * pulse)
        : SnColors.border;
    final paint = Paint()
      ..color = color
      ..style = PaintingStyle.stroke
      ..strokeWidth = active ? 2.4 : 1.6
      ..strokeCap = StrokeCap.round
      ..strokeJoin = StrokeJoin.round;

    const len = 22.0;
    const pad = 6.0;
    final w = size.width;
    final h = size.height;

    final corners = Path()
      // Top-left
      ..moveTo(pad, pad + len)
      ..lineTo(pad, pad)
      ..lineTo(pad + len, pad)
      // Top-right
      ..moveTo(w - pad - len, pad)
      ..lineTo(w - pad, pad)
      ..lineTo(w - pad, pad + len)
      // Bottom-right
      ..moveTo(w - pad, h - pad - len)
      ..lineTo(w - pad, h - pad)
      ..lineTo(w - pad - len, h - pad)
      // Bottom-left
      ..moveTo(pad + len, h - pad)
      ..lineTo(pad, h - pad)
      ..lineTo(pad, h - pad - len);

    canvas.drawPath(corners, paint);
  }

  @override
  bool shouldRepaint(covariant _ScanBracketsPainter oldDelegate) =>
      oldDelegate.active != active || oldDelegate.pulse != pulse;
}

class SnWeightMetric extends StatelessWidget {
  const SnWeightMetric({
    required this.valueText,
    this.unit = 'g',
    this.label,
    this.style,
    super.key,
  });

  final String valueText;
  final String unit;
  final String? label;
  final TextStyle? style;

  @override
  Widget build(BuildContext context) {
    final reduceMotion = MediaQuery.maybeDisableAnimationsOf(context) ?? false;
    final metricStyle = (style ?? SnText.metric(context)).copyWith(
      fontFeatures: SnText.tabular,
    );
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      mainAxisSize: MainAxisSize.min,
      children: [
        if (label != null) ...[
          Text(label!, style: SnText.eyebrow(context, color: SnColors.muted)),
          const SizedBox(height: SnSpace.xs),
        ],
        AnimatedSwitcher(
          duration: reduceMotion ? Duration.zero : SnDuration.weightDigits,
          switchInCurve: SnCurve.ease,
          switchOutCurve: SnCurve.ease,
          transitionBuilder: (child, animation) =>
              FadeTransition(opacity: animation, child: child),
          child: Text(
            unit.isEmpty ? valueText : '$valueText $unit',
            key: ValueKey('$valueText|$unit'),
            style: metricStyle,
          ),
        ),
      ],
    );
  }
}

class SnMacroTile extends StatelessWidget {
  const SnMacroTile({
    required this.label,
    required this.valueText,
    required this.accentColor,
    this.targetValue,
    this.currentValue,
    this.compact = false,
    super.key,
  });

  final String label;
  final String valueText;
  final Color accentColor;
  final double? targetValue;
  final double? currentValue;
  final bool compact;

  @override
  Widget build(BuildContext context) {
    final hasRatio =
        targetValue != null &&
        targetValue! > 0 &&
        currentValue != null &&
        currentValue! >= 0;
    final ratio = hasRatio
        ? (currentValue! / targetValue!).clamp(0.0, 1.0)
        : null;

    return SnCard(
      padding: EdgeInsets.all(compact ? SnSpace.sm : SnSpace.md),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Container(
                width: 8,
                height: 8,
                decoration: BoxDecoration(
                  color: accentColor,
                  shape: BoxShape.circle,
                ),
              ),
              const SizedBox(width: 6),
              Expanded(
                child: Text(
                  label,
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: const TextStyle(
                    color: SnColors.muted,
                    fontSize: 11,
                    fontWeight: FontWeight.w700,
                    letterSpacing: 0.5,
                  ),
                ),
              ),
            ],
          ),
          SizedBox(height: compact ? SnSpace.xs : SnSpace.sm),
          Text(
            valueText,
            style:
                (compact
                        ? Theme.of(context).textTheme.titleMedium
                        : Theme.of(context).textTheme.titleLarge)
                    ?.copyWith(
                      fontFeatures: SnText.tabular,
                      fontWeight: FontWeight.w800,
                    ),
          ),
          if (ratio != null) ...[
            const SizedBox(height: SnSpace.sm),
            ClipRRect(
              borderRadius: BorderRadius.circular(SnRadius.pill),
              child: LinearProgressIndicator(
                value: ratio,
                minHeight: 4,
                backgroundColor: SnColors.subtle,
                color: accentColor,
              ),
            ),
          ],
        ],
      ),
    );
  }
}

class SnPressScale extends StatefulWidget {
  const SnPressScale({required this.child, this.enabled = true, super.key});

  final Widget child;
  final bool enabled;

  @override
  State<SnPressScale> createState() => _SnPressScaleState();
}

class _SnPressScaleState extends State<SnPressScale> {
  bool _pressed = false;

  @override
  Widget build(BuildContext context) {
    final reduceMotion = MediaQuery.maybeDisableAnimationsOf(context) ?? false;
    return Listener(
      onPointerDown: widget.enabled
          ? (_) => setState(() => _pressed = true)
          : null,
      onPointerUp: (_) => setState(() => _pressed = false),
      onPointerCancel: (_) => setState(() => _pressed = false),
      child: AnimatedScale(
        scale: _pressed && !reduceMotion ? 0.98 : 1.0,
        duration: reduceMotion ? Duration.zero : SnDuration.press,
        curve: SnCurve.ease,
        child: widget.child,
      ),
    );
  }
}

class SnResultReveal extends StatefulWidget {
  const SnResultReveal({required this.child, super.key});

  final Widget child;

  @override
  State<SnResultReveal> createState() => _SnResultRevealState();
}

class _SnResultRevealState extends State<SnResultReveal>
    with SingleTickerProviderStateMixin {
  late final AnimationController _controller;

  @override
  void initState() {
    super.initState();
    _controller = AnimationController(
      vsync: this,
      duration: SnDuration.resultReveal,
    );
  }

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    final reduceMotion = MediaQuery.maybeDisableAnimationsOf(context) ?? false;
    if (reduceMotion) {
      _controller.value = 1.0;
    } else if (_controller.status == AnimationStatus.dismissed) {
      _controller.forward();
    }
  }

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final curve = CurvedAnimation(parent: _controller, curve: SnCurve.ease);
    return FadeTransition(
      opacity: curve,
      child: SlideTransition(
        position: Tween<Offset>(
          begin: const Offset(0, 0.03),
          end: Offset.zero,
        ).animate(curve),
        child: widget.child,
      ),
    );
  }
}

class SnSaveCheck extends StatefulWidget {
  const SnSaveCheck({this.size = 24, super.key});

  final double size;

  @override
  State<SnSaveCheck> createState() => _SnSaveCheckState();
}

class _SnSaveCheckState extends State<SnSaveCheck>
    with SingleTickerProviderStateMixin {
  late final AnimationController _controller;

  @override
  void initState() {
    super.initState();
    _controller = AnimationController(
      vsync: this,
      duration: SnDuration.saveCheck,
    );
  }

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    final reduceMotion = MediaQuery.maybeDisableAnimationsOf(context) ?? false;
    if (reduceMotion) {
      _controller.value = 1.0;
    } else if (_controller.status == AnimationStatus.dismissed) {
      HapticFeedback.lightImpact();
      _controller.forward();
    }
  }

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return AnimatedBuilder(
      animation: _controller,
      builder: (context, _) => SizedBox.square(
        dimension: widget.size,
        child: CustomPaint(
          painter: _SaveCheckPainter(
            progress: SnCurve.ease.transform(_controller.value),
          ),
        ),
      ),
    );
  }
}

class _SaveCheckPainter extends CustomPainter {
  const _SaveCheckPainter({required this.progress});

  final double progress;

  @override
  void paint(Canvas canvas, Size size) {
    final center = Offset(size.width / 2, size.height / 2);
    canvas.drawCircle(
      center,
      size.shortestSide / 2,
      Paint()..color = SnColors.successBackground,
    );
    final check = Path()
      ..moveTo(size.width * 0.28, size.height * 0.52)
      ..lineTo(size.width * 0.44, size.height * 0.68)
      ..lineTo(size.width * 0.74, size.height * 0.34);
    final paint = Paint()
      ..color = SnColors.success
      ..style = PaintingStyle.stroke
      ..strokeWidth = math.max(2.0, size.shortestSide * 0.1)
      ..strokeCap = StrokeCap.round
      ..strokeJoin = StrokeJoin.round;
    for (final metric in check.computeMetrics()) {
      canvas.drawPath(
        metric.extractPath(0, metric.length * progress.clamp(0.0, 1.0)),
        paint,
      );
    }
  }

  @override
  bool shouldRepaint(covariant _SaveCheckPainter oldDelegate) =>
      oldDelegate.progress != progress;
}

/// Smooth 200ms fade + subtle settle when switching bottom tabs while keeping
/// the underlying IndexedStack state intact.
class SnTabTransition extends StatefulWidget {
  const SnTabTransition({required this.index, required this.child, super.key});

  final int index;
  final Widget child;

  @override
  State<SnTabTransition> createState() => _SnTabTransitionState();
}

class _SnTabTransitionState extends State<SnTabTransition>
    with SingleTickerProviderStateMixin {
  late final AnimationController _controller;

  @override
  void initState() {
    super.initState();
    _controller = AnimationController(
      vsync: this,
      duration: SnDuration.tab,
      value: 1.0,
    );
  }

  @override
  void didUpdateWidget(covariant SnTabTransition oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.index != widget.index) {
      final reduceMotion =
          MediaQuery.maybeDisableAnimationsOf(context) ?? false;
      if (reduceMotion) {
        _controller.value = 1.0;
      } else {
        HapticFeedback.selectionClick();
        _controller.forward(from: 0.0);
      }
    }
  }

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final curve = CurvedAnimation(parent: _controller, curve: SnCurve.ease);
    return FadeTransition(
      opacity: Tween<double>(begin: 0.6, end: 1.0).animate(curve),
      child: SlideTransition(
        position: Tween<Offset>(
          begin: const Offset(0, 0.012),
          end: Offset.zero,
        ).animate(curve),
        child: widget.child,
      ),
    );
  }
}
