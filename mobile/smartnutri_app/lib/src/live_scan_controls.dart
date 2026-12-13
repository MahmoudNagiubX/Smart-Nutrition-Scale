import 'package:flutter/material.dart';

import 'design_tokens.dart';
import 'sn_artwork.dart';

const runningPhases = {
  'connecting',
  'zeroing',
  'baseline',
  'waiting',
  'settling',
  'confirm',
  'detecting',
};

class LiveScanControls extends StatelessWidget {
  const LiveScanControls({
    super.key,
    required this.grams,
    required this.phase,
    required this.awaitingTare,
    required this.busy,
    required this.onCommand,
  });
  final String phase;
  final String? grams;
  final bool awaitingTare, busy;
  final ValueChanged<String> onCommand;

  @override
  Widget build(BuildContext context) {
    final active = runningPhases.contains(phase);
    final label = switch (phase) {
      'connecting' => 'Connecting scale',
      'zeroing' => 'Keep the plate still',
      'baseline' => 'Checking the empty plate',
      'waiting' => 'Add one food',
      'settling' => 'Waiting for a steady weight',
      'confirm' => 'Move your hands away',
      'detecting' => 'Identifying food',
      'tare_latched' => 'End the previous tare on the scale',
      'plate_unstable' => 'Check calibration and plate',
      'tare_failed' || 'tare_timeout' || 'tare_refused' => 'Zero not confirmed',
      'capture_failed' => 'Check the plate and camera',
      'source_failed' => 'Check the USB connections',
      'disconnected' => 'Connection interrupted',
      _ => awaitingTare ? 'Place an empty plate' : 'Scan paused',
    };
    final command = phase == 'confirm'
        ? 'hands_clear'
        : active
        ? 'stop'
        : awaitingTare
        ? 'tare_empty'
        : 'resume';
    final title = switch (command) {
      'hands_clear' => 'Hands clear',
      'stop' => 'Pause',
      'tare_empty' => 'Tare empty plate',
      _ => 'Resume scan',
    };
    final canPress = !busy || active;
    return Material(
      color: SnColors.warm,
      borderRadius: BorderRadius.circular(26),
      child: Padding(
        padding: const EdgeInsets.all(18),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            if (awaitingTare)
              const SnScanRigArt(height: 126)
            else if (grams != null)
              Padding(
                padding: const EdgeInsets.only(bottom: 16),
                child: AnimatedSwitcher(
                  duration: MediaQuery.disableAnimationsOf(context)
                      ? Duration.zero
                      : const Duration(milliseconds: 270),
                  child: Text(
                    '$grams g',
                    key: ValueKey(grams),
                    style: Theme.of(context).textTheme.headlineLarge?.copyWith(
                      fontFeatures: SnText.tabular,
                      color: SnColors.wine,
                    ),
                  ),
                ),
              ),
            Row(
              children: [
                Icon(
                  active ? Icons.sensors_rounded : Icons.scale_rounded,
                  color: SnColors.primary,
                ),
                const SizedBox(width: 12),
                Expanded(
                  child: Semantics(
                    liveRegion: true,
                    child: AnimatedSwitcher(
                      duration: MediaQuery.disableAnimationsOf(context)
                          ? Duration.zero
                          : const Duration(milliseconds: 230),
                      child: Align(
                        key: ValueKey(label),
                        alignment: Alignment.centerLeft,
                        child: Text(
                          label,
                          style: Theme.of(context).textTheme.titleMedium,
                        ),
                      ),
                    ),
                  ),
                ),
              ],
            ),
            const SizedBox(height: 16),
            if (command == 'stop')
              OutlinedButton.icon(
                onPressed: canPress ? () => onCommand(command) : null,
                icon: const Icon(Icons.pause_rounded),
                label: Text(title),
              )
            else
              FilledButton.icon(
                key: ValueKey('live-' + command),
                onPressed: canPress ? () => onCommand(command) : null,
                icon: Icon(
                  command == 'tare_empty'
                      ? Icons.scale_rounded
                      : Icons.camera_alt_outlined,
                ),
                label: Text(title),
              ),
            if (phase == 'confirm')
              TextButton(
                onPressed: () => onCommand('stop'),
                child: const Text('Pause'),
              ),
          ],
        ),
      ),
    );
  }
}
