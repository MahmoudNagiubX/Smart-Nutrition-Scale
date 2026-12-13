part of 'connected_screens.dart';

class _ActiveMealSummary extends StatelessWidget {
  const _ActiveMealSummary({required this.session, required this.isProcessing});

  final MealSessionSnapshot session;
  final bool isProcessing;

  @override
  Widget build(BuildContext context) {
    final ingredients = session.ingredients.entries.toList(growable: false)
      ..sort((left, right) => left.key.compareTo(right.key));
    final massByFood = ingredients.isEmpty
        ? session.attributedMassG
        : {for (final entry in ingredients) entry.key: entry.value.massG};
    final massEntries = massByFood.entries.toList(growable: false)
      ..sort((left, right) => left.key.compareTo(right.key));
    return SnCard(
      padding: const EdgeInsets.all(SnSpace.lg),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          if (massByFood.isNotEmpty)
            Text(
              'On the plate',
              style: Theme.of(context).textTheme.titleMedium,
            ),
          Center(
            child: SnScanHalo(
              active: isProcessing,
              size: massByFood.isEmpty ? 112 : 168,
              child: SnFoodPlate(
                ingredients: massByFood,
                size: massByFood.isEmpty ? 96 : 152,
              ),
            ),
          ),
          const SizedBox(height: SnSpace.xs),
          Text(
            'Illustration only · measured grams.',
            textAlign: TextAlign.center,
            style: Theme.of(context).textTheme.bodySmall,
          ),
          const SizedBox(height: SnSpace.md),
          if (massByFood.isEmpty)
            Text(
              'No food added yet.',
              textAlign: TextAlign.center,
              style: Theme.of(context).textTheme.bodyMedium,
            )
          else
            ...massEntries.map((entry) {
              final ingredient = session.ingredients[entry.key];
              final energy = ingredient?.energyKcal;
              final source = ingredient?.source?.replaceFirst(
                'USDA FoodData Central',
                'USDA',
              );
              return InkWell(
                key: ValueKey('nutrition-' + entry.key),
                borderRadius: BorderRadius.circular(14),
                onTap: ingredient == null
                    ? null
                    : () => _showNutrients(context, ingredient),
                child: Padding(
                  padding: const EdgeInsets.symmetric(vertical: 9),
                  child: Row(
                    children: [
                      SnFoodVector(foodId: entry.key, size: 44),
                      const SizedBox(width: SnSpace.md),
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(
                              foodDisplayName(entry.key),
                              style: Theme.of(context).textTheme.titleSmall,
                            ),
                            Text(
                              [
                                if (energy == null)
                                  'Energy unavailable'
                                else
                                  '${_displayNumber(energy)} kcal estimate',
                                if (source != null) source,
                              ].join(' · '),
                              style: Theme.of(context).textTheme.bodySmall,
                            ),
                          ],
                        ),
                      ),
                      Text(
                        '${_displayNumber(entry.value)} g',
                        key: ValueKey('ingredient-mass-${entry.key}'),
                        style: Theme.of(context).textTheme.titleSmall
                            ?.copyWith(fontFeatures: SnText.tabular),
                      ),
                      if (ingredient != null)
                        const Icon(
                          Icons.chevron_right_rounded,
                          color: SnColors.muted,
                          size: 20,
                        ),
                    ],
                  ),
                ),
              );
            }),
          const SizedBox(height: SnSpace.md),
          if (session.nutritionComplete)
            _SessionNutritionSummary(session: session)
          else if (massByFood.isNotEmpty)
            SnStateBlock(
              icon: Icons.info_outline_rounded,
              tone: SnTone.warning,
              title: 'Incomplete nutrition',
              body: session.unresolvedMassG.abs() > 0.0005
                  ? 'Totals stay hidden until mass is assigned.'
                  : 'Verified records do not cover every nutrient.',
            ),
        ],
      ),
    );
  }
}

class _SessionNutritionSummary extends StatelessWidget {
  const _SessionNutritionSummary({required this.session});

  final MealSessionSnapshot session;

  @override
  Widget build(BuildContext context) {
    String amount(String key, String unit) {
      final value = session.nutrientTotals[key];
      return value == null ? '—' : '${_displayNumber(value)} $unit';
    }

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text('Nutrition', style: Theme.of(context).textTheme.titleMedium),
        const SizedBox(height: SnSpace.sm),
        Row(
          children: [
            Expanded(
              child: SnMacroTile(
                label: 'Energy',
                valueText: amount('energy_kcal', 'kcal'),
                accentColor: SnColors.primary,
                compact: true,
              ),
            ),
            const SizedBox(width: SnSpace.sm),
            Expanded(
              child: SnMacroTile(
                label: 'Protein',
                valueText: amount('protein_g', 'g'),
                accentColor: SnColors.protein,
                compact: true,
              ),
            ),
          ],
        ),
        const SizedBox(height: SnSpace.sm),
        Row(
          children: [
            Expanded(
              child: SnMacroTile(
                label: 'Carbs',
                valueText: amount('carbohydrate_g', 'g'),
                accentColor: SnColors.carbs,
                compact: true,
              ),
            ),
            const SizedBox(width: SnSpace.sm),
            Expanded(
              child: SnMacroTile(
                label: 'Fat',
                valueText: amount('fat_g', 'g'),
                accentColor: SnColors.fat,
                compact: true,
              ),
            ),
          ],
        ),
      ],
    );
  }
}

Future<void> _pairScale(
  BuildContext context,
  SmartNutriApi api, {
  VoidCallback? onPaired,
}) async {
  String id = '';
  final confirmed = await showDialog<bool>(
    context: context,
    builder: (dialog) => AlertDialog(
      title: const Text('Pair scale'),
      content: TextField(
        autocorrect: false,
        enableSuggestions: false,
        decoration: const InputDecoration(
          labelText: 'Scale ID',
          hintText: 'scale-...',
          helperText: 'Use the device ID recorded during firmware setup.',
        ),
        onChanged: (value) => id = value.trim(),
      ),
      actions: [
        TextButton(
          onPressed: () => Navigator.pop(dialog, false),
          child: const Text('Cancel'),
        ),
        FilledButton(
          onPressed: () => Navigator.pop(dialog, true),
          child: const Text('Pair'),
        ),
      ],
    ),
  );
  if (confirmed != true || !context.mounted) return;
  final messenger = ScaffoldMessenger.of(context);
  try {
    if (!RegExp(r'^scale-[0-9a-f]{12}$').hasMatch(id))
      throw const FormatException();
    await api.registerDevice(id);
    onPaired?.call();
    if (context.mounted)
      messenger.showSnackBar(const SnackBar(content: Text('Scale paired')));
  } catch (_) {
    if (context.mounted)
      messenger.showSnackBar(
        const SnackBar(
          content: Text('Check the device ID from firmware setup.'),
        ),
      );
  }
}

class _ScaleConnectionStatus extends StatelessWidget {
  const _ScaleConnectionStatus({
    required this.scale,
    this.showNotConfigured = false,
  });

  final String scale;
  final bool showNotConfigured;

  @override
  Widget build(BuildContext context) {
    final (title, message, color) = switch (scale) {
      'ready' => (
        'Scale ready',
        'The paired scale is online and calibrated.',
        SnColors.success,
      ),
      'waiting' => (
        'Waiting for live weight',
        'Waiting for a current reading from the scale.',
        SnColors.warning,
      ),
      'warming' => (
        'Stabilizing',
        'Scale is warming up; keep the plate still.',
        SnColors.warning,
      ),
      'unstable' => (
        'Unstable weight',
        'Wait for the scale reading to settle.',
        SnColors.warning,
      ),
      'calibration_required' => (
        'Calibration required',
        'Complete and verify scale calibration before scanning.',
        SnColors.error,
      ),
      'not_configured' when showNotConfigured => (
        'Scale not configured',
        'Pair and configure a scale before scanning.',
        SnColors.warning,
      ),
      _ => (
        'Scale offline',
        'Check Wi-Fi, power, pairing, and the laptop service.',
        SnColors.error,
      ),
    };
    return SnCard(
      color: SnColors.canvas,
      padding: const EdgeInsets.all(SnSpace.md),
      child: Row(
        children: [
          Icon(
            scale == 'ready' ||
                    scale == 'waiting' ||
                    scale == 'warming' ||
                    scale == 'unstable'
                ? Icons.scale_rounded
                : Icons.wifi_off_rounded,
            color: color,
          ),
          const SizedBox(width: SnSpace.sm),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(title, style: Theme.of(context).textTheme.titleSmall),
                const SizedBox(height: 2),
                Text(message, style: Theme.of(context).textTheme.bodySmall),
              ],
            ),
          ),
        ],
      ),
    );
  }
}

Future<void> _showNutrients(
  BuildContext context,
  MealIngredient item,
) => showModalBottomSheet<void>(
  context: context,
  useSafeArea: true,
  showDragHandle: true,
  isScrollControlled: true,
  builder: (sheet) => SingleChildScrollView(
    padding: const EdgeInsets.fromLTRB(24, 0, 24, 32),
    child: Column(
      mainAxisSize: MainAxisSize.min,
      children: [
        Row(
          children: [
            SnFoodVector(foodId: item.foodId, size: 62),
            const SizedBox(width: 16),
            Expanded(
              child: Text(
                foodDisplayName(item.foodId),
                style: Theme.of(sheet).textTheme.titleLarge,
              ),
            ),
            Text(
              '${_displayNumber(item.massG)} g',
              style: Theme.of(sheet).textTheme.titleMedium,
            ),
          ],
        ),
        const Divider(height: 36),
        for (final field in const [
          ('Energy', 'energy_kcal', 'kcal'),
          ('Protein', 'protein_g', 'g'),
          ('Carbs', 'carbohydrate_g', 'g'),
          ('Fat', 'fat_g', 'g'),
          ('Fiber', 'fiber_g', 'g'),
          ('Sugars', 'sugar_g', 'g'),
          ('Sodium', 'sodium_mg', 'mg'),
        ])
          Padding(
            padding: const EdgeInsets.symmetric(vertical: 7),
            child: Row(
              children: [
                Expanded(child: Text(field.$1)),
                Text(
                  item.nutrientsTotal[field.$2] == null
                      ? 'Unavailable'
                      : '${_displayNumber(item.nutrientsTotal[field.$2])} ${field.$3}',
                  style: Theme.of(sheet).textTheme.titleMedium,
                ),
              ],
            ),
          ),
        const Divider(height: 32),
        Text(
          [
            item.source ?? 'No verified record',
            if (item.sourceRecordId != null) item.sourceRecordId!,
          ].join('  '),
          style: Theme.of(sheet).textTheme.bodySmall,
        ),
      ],
    ),
  ),
);
