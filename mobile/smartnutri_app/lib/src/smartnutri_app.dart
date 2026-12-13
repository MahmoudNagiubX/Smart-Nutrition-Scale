import 'package:flutter/material.dart';

import 'api_client.dart';
import 'connected_screens.dart';
import 'design_tokens.dart';
import 'food_illustrations.dart';
import 'secure_token_vault.dart';
import 'sn_artwork.dart';
import 'sn_bottom_nav.dart';
import 'sn_components.dart';
import 'sn_plate_mark.dart';

ThemeData _buildTheme() {
  final scheme =
      ColorScheme.fromSeed(
        seedColor: SnColors.primary,
        brightness: Brightness.light,
      ).copyWith(
        primary: SnColors.primary,
        onPrimary: SnColors.canvas,
        secondary: SnColors.pressed,
        secondaryContainer: SnColors.subtle,
        onSecondaryContainer: SnColors.ink,
        surface: SnColors.canvas,
        onSurface: SnColors.ink,
        error: SnColors.error,
      );

  return ThemeData(
    useMaterial3: true,
    colorScheme: scheme,
    scaffoldBackgroundColor: SnColors.warm,
    // Use Android's rounder system sans-serif where supported, with Roboto fallback.
    // No external font is downloaded or bundled.
    fontFamily: SnText.fontFamily,
    fontFamilyFallback: SnText.fontFallback,
    textTheme: const TextTheme(
      displaySmall: TextStyle(
        color: SnColors.ink,
        fontSize: 44,
        fontWeight: FontWeight.w800,
        height: 1.12,
        letterSpacing: -1.3,
      ),
      headlineSmall: TextStyle(
        color: SnColors.ink,
        fontSize: 32,
        fontWeight: FontWeight.w800,
        height: 1.18,
        letterSpacing: -0.85,
      ),
      titleLarge: TextStyle(
        color: SnColors.ink,
        fontSize: 22,
        fontWeight: FontWeight.w700,
        height: 1.28,
        letterSpacing: -0.3,
      ),
      titleMedium: TextStyle(
        color: SnColors.ink,
        fontSize: 17.5,
        fontWeight: FontWeight.w700,
        height: 1.38,
      ),
      titleSmall: TextStyle(
        color: SnColors.ink,
        fontSize: 15.5,
        fontWeight: FontWeight.w700,
        height: 1.35,
      ),
      bodyLarge: TextStyle(
        color: SnColors.ink,
        fontSize: 17,
        fontWeight: FontWeight.w400,
        height: 1.48,
      ),
      bodyMedium: TextStyle(
        color: SnColors.secondary,
        fontSize: 16,
        fontWeight: FontWeight.w400,
        height: 1.45,
      ),
      bodySmall: TextStyle(
        color: SnColors.muted,
        fontSize: 13,
        fontWeight: FontWeight.w500,
        height: 1.42,
      ),
      labelLarge: TextStyle(
        fontSize: 15.5,
        fontWeight: FontWeight.w700,
        height: 1.25,
      ),
    ),
    appBarTheme: const AppBarTheme(
      backgroundColor: SnColors.canvas,
      foregroundColor: SnColors.ink,
      elevation: 0,
      scrolledUnderElevation: 0,
      centerTitle: false,
      titleTextStyle: TextStyle(
        color: SnColors.ink,
        fontSize: 20,
        fontWeight: FontWeight.w800,
        letterSpacing: -0.4,
      ),
    ),
    filledButtonTheme: FilledButtonThemeData(
      style: FilledButton.styleFrom(
        backgroundColor: SnColors.primary,
        foregroundColor: SnColors.canvas,
        disabledBackgroundColor: const Color(0xFFF1E1E3),
        disabledForegroundColor: SnColors.muted,
        minimumSize: const Size.fromHeight(56),
        padding: const EdgeInsets.symmetric(
          horizontal: SnSpace.page,
          vertical: 14,
        ),
        textStyle: const TextStyle(fontSize: 15, fontWeight: FontWeight.w700),
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(18)),
      ),
    ),
    outlinedButtonTheme: OutlinedButtonThemeData(
      style: OutlinedButton.styleFrom(
        foregroundColor: SnColors.ink,
        backgroundColor: SnColors.canvas,
        side: const BorderSide(color: SnColors.border, width: 1.3),
        minimumSize: const Size.fromHeight(52),
        padding: const EdgeInsets.symmetric(
          horizontal: SnSpace.lg,
          vertical: 14,
        ),
        textStyle: const TextStyle(fontSize: 15, fontWeight: FontWeight.w700),
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(18)),
      ),
    ),
    textButtonTheme: TextButtonThemeData(
      style: TextButton.styleFrom(
        foregroundColor: SnColors.primary,
        minimumSize: const Size(48, 48),
        padding: const EdgeInsets.symmetric(
          horizontal: SnSpace.md,
          vertical: 10,
        ),
        textStyle: const TextStyle(fontSize: 14, fontWeight: FontWeight.w700),
      ),
    ),
    inputDecorationTheme: InputDecorationTheme(
      filled: true,
      fillColor: SnColors.subtle,
      contentPadding: const EdgeInsets.symmetric(
        horizontal: SnSpace.lg,
        vertical: SnSpace.lg,
      ),
      border: OutlineInputBorder(
        borderRadius: BorderRadius.circular(SnRadius.field),
        borderSide: const BorderSide(color: SnColors.border),
      ),
      enabledBorder: OutlineInputBorder(
        borderRadius: BorderRadius.circular(SnRadius.field),
        borderSide: const BorderSide(color: SnColors.border),
      ),
      focusedBorder: OutlineInputBorder(
        borderRadius: BorderRadius.circular(SnRadius.field),
        borderSide: const BorderSide(color: SnColors.primary, width: 1.5),
      ),
      errorBorder: OutlineInputBorder(
        borderRadius: BorderRadius.circular(SnRadius.field),
        borderSide: const BorderSide(color: SnColors.error, width: 1.3),
      ),
      focusedErrorBorder: OutlineInputBorder(
        borderRadius: BorderRadius.circular(SnRadius.field),
        borderSide: const BorderSide(color: SnColors.error, width: 1.5),
      ),
      labelStyle: const TextStyle(color: SnColors.secondary),
    ),
    dialogTheme: DialogThemeData(
      backgroundColor: SnColors.canvas,
      surfaceTintColor: Colors.transparent,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(SnRadius.hero),
      ),
    ),
    bottomSheetTheme: const BottomSheetThemeData(
      backgroundColor: SnColors.canvas,
      surfaceTintColor: Colors.transparent,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(
          top: Radius.circular(SnRadius.sheet),
        ),
      ),
    ),
    snackBarTheme: SnackBarThemeData(
      backgroundColor: SnColors.ink,
      contentTextStyle: const TextStyle(
        color: SnColors.canvas,
        fontSize: 14,
        fontWeight: FontWeight.w600,
      ),
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(SnRadius.field),
      ),
      behavior: SnackBarBehavior.floating,
    ),
    chipTheme: ChipThemeData(
      backgroundColor: SnColors.subtle,
      selectedColor: SnColors.soft,
      labelStyle: const TextStyle(
        color: SnColors.ink,
        fontSize: 13,
        fontWeight: FontWeight.w600,
      ),
      secondaryLabelStyle: const TextStyle(
        color: SnColors.pressed,
        fontSize: 13,
        fontWeight: FontWeight.w700,
      ),
      side: const BorderSide(color: SnColors.border),
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(SnRadius.pill),
      ),
    ),
    navigationBarTheme: NavigationBarThemeData(
      height: 66,
      backgroundColor: Colors.transparent,
      elevation: 0,
      indicatorColor: SnColors.soft,
      indicatorShape: const StadiumBorder(),
      labelTextStyle: WidgetStateProperty.resolveWith((states) {
        final selected = states.contains(WidgetState.selected);
        return TextStyle(
          color: selected ? SnColors.pressed : SnColors.muted,
          fontSize: 11,
          fontWeight: selected ? FontWeight.w700 : FontWeight.w500,
        );
      }),
      iconTheme: WidgetStateProperty.resolveWith((states) {
        final selected = states.contains(WidgetState.selected);
        return IconThemeData(
          color: selected ? SnColors.pressed : SnColors.muted,
          size: 22,
        );
      }),
    ),
  );
}

class FixtureAddition {
  const FixtureAddition({required this.food, required this.grams});

  final String food;
  final int grams;
}

class FixtureMeal {
  const FixtureMeal({required this.number, required this.additions});

  final int number;
  final List<FixtureAddition> additions;
}

class SmartNutriApp extends StatelessWidget {
  SmartNutriApp({
    super.key,
    SmartNutriApi? api,
    String? defaultApiEndpoint,
    bool enableDeveloperFixturePreview = false,
  })
    : api =
          api ??
          SmartNutriApiClient(
            tokenVault: const AndroidSecureTokenVault(),
            allowInsecureLoopbackTest: const bool.fromEnvironment(
              'SMARTNUTRI_ALLOW_LOOPBACK_TEST',
              defaultValue: false,
            ),
            allowInsecureLanDemo: const bool.fromEnvironment(
              'SMARTNUTRI_ALLOW_LAN_DEMO',
              defaultValue: false,
            ),
          ),
      defaultApiEndpoint =
          defaultApiEndpoint ??
          const String.fromEnvironment('SMARTNUTRI_API_URL', defaultValue: ''),
      _enableDeveloperFixturePreview = enableDeveloperFixturePreview;

  final SmartNutriApi api;
  final String defaultApiEndpoint;
  final bool _enableDeveloperFixturePreview;

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'Smart Nutrition',
      debugShowCheckedModeBanner: false,
      theme: _buildTheme(),
      home: SmartNutriLanding(
        api: api,
        defaultEndpoint: defaultApiEndpoint,
        buildFixturePreview: _enableDeveloperFixturePreview
            ? (onExit) => SmartNutriShell(onExitPreview: onExit)
            : null,
      ),
    );
  }
}

class SmartNutriShell extends StatefulWidget {
  const SmartNutriShell({this.onExitPreview, super.key});

  final VoidCallback? onExitPreview;

  @override
  State<SmartNutriShell> createState() => _SmartNutriShellState();
}

class _SmartNutriShellState extends State<SmartNutriShell> {
  int _selectedTab = 0;
  bool _fixtureMode = false;
  int _flowStep = 0;
  String _selectedFood = 'Apple';
  final TextEditingController _gramsController = TextEditingController(
    text: '100',
  );
  final List<FixtureAddition> _currentAdditions = [];
  final List<FixtureMeal> _fixtureMeals = [];

  void _startFixtureFlow() {
    setState(() {
      _fixtureMode = true;
      _selectedTab = 1;
      _flowStep = 0;
      _currentAdditions.clear();
      _selectedFood = 'Apple';
      _gramsController.text = '100';
    });
  }

  void _addFixtureAddition(FixtureAddition addition) {
    setState(() => _currentAdditions.add(addition));
  }

  void _saveFixtureMeal() {
    if (_currentAdditions.isEmpty) return;
    setState(() {
      _fixtureMeals.add(
        FixtureMeal(
          number: _fixtureMeals.length + 1,
          additions: List<FixtureAddition>.unmodifiable(_currentAdditions),
        ),
      );
      _currentAdditions.clear();
      _flowStep = 4;
    });
  }

  void _startAnotherFixture() {
    setState(() {
      _flowStep = 0;
      _currentAdditions.clear();
      _selectedFood = 'Apple';
      _gramsController.text = '100';
    });
  }

  void _resetFixtureData() {
    setState(() {
      _selectedTab = 0;
      _fixtureMode = false;
      _flowStep = 0;
      _currentAdditions.clear();
      _fixtureMeals.clear();
      _selectedFood = 'Apple';
      _gramsController.text = '100';
    });
  }

  @override
  void dispose() {
    _gramsController.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final screens = <Widget>[
      TodayScreen(
        fixtureMode: _fixtureMode,
        meals: _fixtureMeals,
        onOpenDiary: () => setState(() => _selectedTab = 2),
        onStartFixture: _startFixtureFlow,
      ),
      ScanScreen(
        fixtureMode: _fixtureMode,
        step: _flowStep,
        selectedFood: _selectedFood,
        gramsController: _gramsController,
        additions: _currentAdditions,
        onStartFixture: _startFixtureFlow,
        onStartFlow: () => setState(() => _flowStep = 1),
        onAcknowledgeTare: () => setState(() => _flowStep = 2),
        onSelectFood: (food) => setState(() => _selectedFood = food),
        onAddAddition: _addFixtureAddition,
        onReview: () => setState(() => _flowStep = 3),
        onSave: _saveFixtureMeal,
        onStartAnother: _startAnotherFixture,
      ),
      DiaryScreen(fixtureMode: _fixtureMode, meals: _fixtureMeals),
      ProfileScreen(
        fixtureMode: _fixtureMode,
        onResetFixtureData: _resetFixtureData,
        onExitPreview: widget.onExitPreview,
      ),
    ];

    return Scaffold(
      body: SafeArea(
        bottom: false,
        child: Column(
          children: [
            _AppHeader(fixtureMode: _fixtureMode),
            Expanded(
              child: SnTabTransition(
                index: _selectedTab,
                child: IndexedStack(index: _selectedTab, children: screens),
              ),
            ),
          ],
        ),
      ),
      bottomNavigationBar: SnInsetNavigationBar(
        selectedIndex: _selectedTab,
        onDestinationSelected: (index) => setState(() => _selectedTab = index),
        destinations: const [
          NavigationDestination(
            key: ValueKey('today-tab'),
            icon: Icon(Icons.wb_sunny_outlined),
            selectedIcon: Icon(Icons.wb_sunny_rounded),
            label: 'Today',
          ),
          NavigationDestination(
            key: ValueKey('scan-tab'),
            icon: Icon(Icons.center_focus_weak_rounded),
            selectedIcon: Icon(Icons.center_focus_strong_rounded),
            label: 'Scan',
          ),
          NavigationDestination(
            key: ValueKey('diary-tab'),
            icon: Icon(Icons.menu_book_outlined),
            selectedIcon: Icon(Icons.menu_book_rounded),
            label: 'Diary',
          ),
          NavigationDestination(
            key: ValueKey('profile-tab'),
            icon: Icon(Icons.person_outline_rounded),
            selectedIcon: Icon(Icons.person_rounded),
            label: 'Profile',
          ),
        ],
      ),
    );
  }
}

class _AppHeader extends StatelessWidget {
  const _AppHeader({required this.fixtureMode});

  final bool fixtureMode;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.fromLTRB(
        SnSpace.page,
        SnSpace.md,
        SnSpace.page,
        SnSpace.md,
      ),
      decoration: const BoxDecoration(
        color: SnColors.canvas,
        border: Border(bottom: BorderSide(color: SnColors.border)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              const SnPlateMark(size: 28),
              const SizedBox(width: SnSpace.md),
              Expanded(
                child: Text(
                  'Smart Nutrition',
                  style: Theme.of(context).textTheme.titleLarge,
                ),
              ),
              const SnStatusBadge(label: 'LOCAL PREVIEW'),
            ],
          ),
          if (fixtureMode) ...[
            const SizedBox(height: SnSpace.sm),
            const SnDemoBadge(label: 'DEMO MODE · manual fixture values only'),
          ],
        ],
      ),
    );
  }
}

class TodayScreen extends StatelessWidget {
  const TodayScreen({
    required this.fixtureMode,
    required this.meals,
    required this.onOpenDiary,
    required this.onStartFixture,
    super.key,
  });

  final bool fixtureMode;
  final List<FixtureMeal> meals;
  final VoidCallback onOpenDiary;
  final VoidCallback onStartFixture;

  @override
  Widget build(BuildContext context) {
    return SnEditorialBackdrop(
      variant: SnBackdropVariant.today,
      child: Center(
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 540),
          child: ListView(
            padding: const EdgeInsets.fromLTRB(
              SnSpace.page,
              SnSpace.xl,
              SnSpace.page,
              SnSpace.xxl,
            ),
            children: [
              const _PageHeading(
                eyebrow: 'TODAY',
                title: 'Today',
                description: 'Saved meals appear here.',
                compact: true,
              ),
              const SizedBox(height: SnSpace.xl),
              SnResultReveal(
                child: SnCard(
                  color: SnColors.warm,
                  radius: SnRadius.hero,
                  padding: const EdgeInsets.all(SnSpace.lg),
                  child: Row(
                    children: [
                      const SnPlateRing(
                        progress: 0,
                        hasTarget: false,
                        size: 84,
                      ),
                      const SizedBox(width: SnSpace.lg),
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(
                              fixtureMode && meals.isNotEmpty
                                  ? '${meals.length} fixture ${meals.length == 1 ? 'meal' : 'meals'}'
                                  : 'No meals yet',
                              style: Theme.of(context).textTheme.titleMedium,
                            ),
                          ],
                        ),
                      ),
                    ],
                  ),
                ),
              ),
              const SizedBox(height: SnSpace.md),
              if (fixtureMode && meals.isNotEmpty) ...[
                _SectionHeading(
                  title: 'Fixture entries',
                  actionLabel: 'Open diary',
                  onAction: onOpenDiary,
                ),
                const SizedBox(height: SnSpace.sm),
                ...meals.map(
                  (meal) => _FixtureMealCard(meal: meal, compact: true),
                ),
                const SizedBox(height: SnSpace.sm),
                OutlinedButton.icon(
                  key: const ValueKey('another-fixture-from-today'),
                  onPressed: onStartFixture,
                  icon: const Icon(Icons.add_rounded),
                  label: const Text('Add another fixture meal'),
                ),
              ] else ...[
                SnPressScale(
                  child: FilledButton.icon(
                    key: const ValueKey('fixture-preview-from-today'),
                    onPressed: onStartFixture,
                    icon: const Icon(Icons.play_circle_outline_rounded),
                    label: const Text('Preview scan'),
                  ),
                ),
              ],
            ],
          ),
        ),
      ),
    );
  }
}

class ScanScreen extends StatefulWidget {
  const ScanScreen({
    required this.fixtureMode,
    required this.step,
    required this.selectedFood,
    required this.gramsController,
    required this.additions,
    required this.onStartFixture,
    required this.onStartFlow,
    required this.onAcknowledgeTare,
    required this.onSelectFood,
    required this.onAddAddition,
    required this.onReview,
    required this.onSave,
    required this.onStartAnother,
    super.key,
  });

  final bool fixtureMode;
  final int step;
  final String selectedFood;
  final TextEditingController gramsController;
  final List<FixtureAddition> additions;
  final VoidCallback onStartFixture;
  final VoidCallback onStartFlow;
  final VoidCallback onAcknowledgeTare;
  final ValueChanged<String> onSelectFood;
  final ValueChanged<FixtureAddition> onAddAddition;
  final VoidCallback onReview;
  final VoidCallback onSave;
  final VoidCallback onStartAnother;

  @override
  State<ScanScreen> createState() => _ScanScreenState();
}

class _ScanScreenState extends State<ScanScreen> {
  String? _entryError;

  void _addEvent() {
    final grams = int.tryParse(widget.gramsController.text.trim());
    if (grams == null || grams < 1 || grams > 5000) {
      setState(
        () => _entryError = 'Enter a whole number from 1 to 5,000 grams.',
      );
      return;
    }
    widget.onAddAddition(
      FixtureAddition(food: widget.selectedFood, grams: grams),
    );
    setState(() => _entryError = null);
  }

  @override
  Widget build(BuildContext context) {
    final reduceMotion = MediaQuery.maybeDisableAnimationsOf(context) ?? false;
    return SnEditorialBackdrop(
      variant: SnBackdropVariant.scan,
      child: Center(
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 540),
          child: ListView(
            padding: const EdgeInsets.fromLTRB(
              SnSpace.page,
              SnSpace.xl,
              SnSpace.page,
              SnSpace.xxl,
            ),
            children: [
              _PageHeading(
                eyebrow: widget.fixtureMode ? 'FIXTURE SESSION' : 'SMART SCAN',
                title: widget.fixtureMode ? 'Fixture session.' : 'Scan a meal.',
                description: null,
              ),
              const SizedBox(height: SnSpace.xl),
              AnimatedSwitcher(
                duration: reduceMotion ? Duration.zero : SnDuration.screen,
                switchInCurve: SnCurve.ease,
                switchOutCurve: SnCurve.ease,
                child: KeyedSubtree(
                  key: ValueKey('${widget.fixtureMode}-${widget.step}'),
                  child: !widget.fixtureMode
                      ? _liveUnavailable(context)
                      : _fixtureFlow(context),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }

  Widget _liveUnavailable(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        const SnStateBlock(
          icon: Icons.sensors_off_rounded,
          title: 'Scan unavailable',
          body: 'Connect service, camera and scale.',
        ),
        const SizedBox(height: SnSpace.lg),
        SnPressScale(
          child: FilledButton.icon(
            key: const ValueKey('fixture-preview'),
            onPressed: widget.onStartFixture,
            icon: const Icon(Icons.science_outlined),
            label: const Text('Preview scan'),
          ),
        ),
        const SizedBox(height: SnSpace.lg),
        SnResultReveal(
          child: SnCard(
            color: SnColors.warm,
            radius: SnRadius.hero,
            padding: const EdgeInsets.fromLTRB(
              SnSpace.lg,
              SnSpace.lg,
              SnSpace.lg,
              SnSpace.md,
            ),
            child: Column(
              children: [
                const SnScanRigArt(height: 128),
                const SizedBox(height: SnSpace.sm),
                Text(
                  'Tare an empty plate, then add food.',
                  textAlign: TextAlign.center,
                  style: Theme.of(context).textTheme.bodySmall,
                ),
              ],
            ),
          ),
        ),
      ],
    );
  }

  Widget _fixtureFlow(BuildContext context) {
    if (widget.step == 0) {
      return _FlowPanel(
        step: 1,
        title: 'Start a fixture session',
        body: 'Manual values only; no device is contacted.',
        buttonLabel: 'Start fixture session',
        buttonKey: const ValueKey('begin-fixture-flow'),
        onPressed: widget.onStartFlow,
      );
    }
    if (widget.step == 1) {
      return _FlowPanel(
        step: 2,
        title: 'Confirm a virtual tare',
        body: 'No hardware tare is sent.',
        buttonLabel: 'Acknowledge fixture tare',
        buttonKey: const ValueKey('fixture-tare'),
        onPressed: widget.onAcknowledgeTare,
      );
    }
    if (widget.step == 2) return _eventEntry(context);
    if (widget.step == 3) return _reviewPanel(context);
    return _savedPanel(context);
  }

  Widget _eventEntry(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        const _StepMarker(number: 3, label: 'Manual fixture input'),
        const SizedBox(height: SnSpace.md),
        SnCard(
          padding: const EdgeInsets.all(SnSpace.page),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Text(
                'Add a food event',
                style: Theme.of(context).textTheme.titleLarge,
              ),
              const SizedBox(height: SnSpace.xs),
              Text(
                'Manual fixture values; no model prediction.',
                style: Theme.of(context).textTheme.bodyMedium,
              ),
              const SizedBox(height: SnSpace.lg),
              DropdownButtonFormField<String>(
                key: const ValueKey('fixture-food'),
                initialValue: widget.selectedFood,
                decoration: const InputDecoration(labelText: 'Demo food label'),
                items: const [
                  DropdownMenuItem(
                    value: 'Apple',
                    child: Text('Apple · demo label'),
                  ),
                  DropdownMenuItem(
                    value: 'Bread',
                    child: Text('Bread · demo label'),
                  ),
                  DropdownMenuItem(
                    value: 'Rice',
                    child: Text('Rice · demo label'),
                  ),
                ],
                onChanged: (value) {
                  if (value != null) widget.onSelectFood(value);
                },
              ),
              const SizedBox(height: SnSpace.md),
              TextField(
                key: const ValueKey('fixture-grams'),
                controller: widget.gramsController,
                keyboardType: const TextInputType.numberWithOptions(
                  decimal: false,
                ),
                decoration: const InputDecoration(
                  labelText: 'Sample mass',
                  suffixText: 'g',
                ),
              ),
              if (_entryError != null) ...[
                const SizedBox(height: SnSpace.sm),
                Text(
                  _entryError!,
                  style: TextStyle(color: Theme.of(context).colorScheme.error),
                ),
              ],
              const SizedBox(height: SnSpace.lg),
              OutlinedButton.icon(
                key: const ValueKey('add-fixture-event'),
                onPressed: _addEvent,
                icon: const Icon(Icons.add_rounded),
                label: const Text('Add fixture event'),
              ),
              if (widget.additions.isNotEmpty) ...[
                const SizedBox(height: SnSpace.lg),
                const Divider(color: SnColors.border),
                const SizedBox(height: SnSpace.sm),
                ...widget.additions.map(
                  (entry) => _AdditionRow(addition: entry),
                ),
                const SizedBox(height: SnSpace.md),
                SnPressScale(
                  child: FilledButton(
                    key: const ValueKey('review-fixture-meal'),
                    onPressed: widget.onReview,
                    child: const Text('Review fixture meal'),
                  ),
                ),
              ],
            ],
          ),
        ),
      ],
    );
  }

  Widget _reviewPanel(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        const _StepMarker(number: 4, label: 'Review before saving'),
        const SizedBox(height: SnSpace.md),
        SnCard(
          padding: const EdgeInsets.all(SnSpace.page),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                'Fixture meal',
                style: Theme.of(context).textTheme.titleLarge,
              ),
              const SizedBox(height: SnSpace.md),
              Center(
                child: SnFoodPlate(
                  size: 164,
                  ingredients: {
                    for (final entry in widget.additions)
                      switch (entry.food.toLowerCase()) {
                        'apple' => 'apple_raw',
                        'bread' => 'bread_white',
                        'rice' => 'rice_cooked',
                        _ => entry.food.toLowerCase(),
                      }: entry.grams
                          .toDouble(),
                  },
                ),
              ),
              const SizedBox(height: SnSpace.md),
              ...widget.additions.map((entry) => _AdditionRow(addition: entry)),
              const SizedBox(height: SnSpace.md),
              const SnStateBlock(
                icon: Icons.info_outline_rounded,
                tone: SnTone.info,
                title: 'Demo nutrition',
                body: 'Nutrition is not calculated in this demo.',
              ),
              const SizedBox(height: SnSpace.lg),
              SnPressScale(
                child: FilledButton.icon(
                  key: const ValueKey('save-fixture-meal'),
                  onPressed: widget.onSave,
                  icon: const Icon(Icons.bookmark_add_outlined),
                  label: const Text('Save to fixture diary'),
                ),
              ),
            ],
          ),
        ),
      ],
    );
  }

  Widget _savedPanel(BuildContext context) {
    return SnResultReveal(
      child: SnCard(
        padding: const EdgeInsets.all(SnSpace.page),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            const Row(
              children: [
                Icon(
                  Icons.check_circle_outline_rounded,
                  color: SnColors.success,
                  size: 28,
                ),
                SizedBox(width: SnSpace.sm),
                SnStatusBadge(label: 'SAVED IN MEMORY', tone: SnTone.success),
              ],
            ),
            const SizedBox(height: SnSpace.md),
            Text(
              'Fixture meal saved',
              style: Theme.of(context).textTheme.titleLarge,
            ),
            const SizedBox(height: SnSpace.xs),
            Text(
              'Stored in memory for this run only.',
              style: Theme.of(context).textTheme.bodyMedium,
            ),
            const SizedBox(height: SnSpace.lg),
            SnPressScale(
              child: FilledButton.icon(
                key: const ValueKey('start-another-fixture'),
                onPressed: widget.onStartAnother,
                icon: const Icon(Icons.add_rounded),
                label: const Text('Start another fixture session'),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class DiaryScreen extends StatelessWidget {
  const DiaryScreen({
    required this.fixtureMode,
    required this.meals,
    super.key,
  });

  final bool fixtureMode;
  final List<FixtureMeal> meals;

  @override
  Widget build(BuildContext context) {
    return SnEditorialBackdrop(
      variant: SnBackdropVariant.diary,
      child: Center(
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 540),
          child: ListView(
            padding: const EdgeInsets.fromLTRB(
              SnSpace.page,
              SnSpace.xl,
              SnSpace.page,
              SnSpace.xxl,
            ),
            children: [
              const _PageHeading(
                eyebrow: 'DIARY',
                title: 'Diary',
                description: 'Saved meals only.',
                compact: true,
              ),
              const SizedBox(height: SnSpace.xl),
              if (!fixtureMode || meals.isEmpty)
                SnCard(
                  color: SnColors.warm,
                  radius: SnRadius.card,
                  padding: const EdgeInsets.all(SnSpace.lg),
                  child: Row(
                    children: [
                      const SnEmptyPlateArt(size: 60),
                      const SizedBox(width: SnSpace.lg),
                      Text(
                        'No saved meals',
                        style: Theme.of(context).textTheme.titleMedium,
                      ),
                    ],
                  ),
                )
              else ...[
                ...meals.reversed.map((meal) => _FixtureMealCard(meal: meal)),
              ],
            ],
          ),
        ),
      ),
    );
  }
}

class ProfileScreen extends StatelessWidget {
  const ProfileScreen({
    required this.fixtureMode,
    required this.onResetFixtureData,
    this.onExitPreview,
    super.key,
  });

  final bool fixtureMode;
  final VoidCallback onResetFixtureData;
  final VoidCallback? onExitPreview;

  @override
  Widget build(BuildContext context) {
    return SnEditorialBackdrop(
      variant: SnBackdropVariant.profile,
      child: Center(
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 540),
          child: ListView(
            padding: const EdgeInsets.fromLTRB(
              SnSpace.page,
              SnSpace.xl,
              SnSpace.page,
              SnSpace.xxl,
            ),
            children: [
              const _PageHeading(
                eyebrow: 'PROFILE',
                title: 'Profile',
                description: 'Local service and device status.',
                compact: true,
              ),
              const SizedBox(height: SnSpace.lg),
              const SnResultReveal(
                child: SnCard(
                  color: SnColors.warm,
                  radius: SnRadius.hero,
                  padding: EdgeInsets.all(SnSpace.md),
                  child: SnProfileSystemArt(height: 88),
                ),
              ),
              const SizedBox(height: SnSpace.lg),
              SnCard(
                padding: const EdgeInsets.all(SnSpace.page),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      'Connections',
                      style: Theme.of(context).textTheme.titleLarge,
                    ),
                    const SizedBox(height: SnSpace.lg),
                    const _ConnectionRow(
                      icon: Icons.hub_outlined,
                      title: 'Local service',
                      detail: 'Not connected',
                    ),
                    const Divider(height: 24, color: SnColors.border),
                    const _ConnectionRow(
                      icon: Icons.camera_alt_outlined,
                      title: 'Camera',
                      detail: 'Not configured',
                    ),
                    const Divider(height: 24, color: SnColors.border),
                    const _ConnectionRow(
                      icon: Icons.scale_outlined,
                      title: 'Scale',
                      detail: 'Not configured',
                    ),
                  ],
                ),
              ),
              if (fixtureMode)
                Padding(
                  padding: const EdgeInsets.only(top: SnSpace.md),
                  child: Text(
                    'Demo values reset when the app closes.',
                    style: Theme.of(context).textTheme.bodySmall,
                  ),
                ),
              if (fixtureMode)
                OutlinedButton.icon(
                  key: const ValueKey('reset-fixture-data'),
                  onPressed: onResetFixtureData,
                  icon: const Icon(Icons.restart_alt_rounded),
                  label: const Text('Reset fixture preview'),
                ),
              if (onExitPreview != null) ...[
                const SizedBox(height: SnSpace.sm),
                OutlinedButton.icon(
                  key: const ValueKey('return-to-service-setup'),
                  onPressed: onExitPreview,
                  icon: const Icon(Icons.arrow_back_rounded),
                  label: const Text('Return to service setup'),
                ),
              ],
            ],
          ),
        ),
      ),
    );
  }
}

class _PageHeading extends StatelessWidget {
  const _PageHeading({
    required this.eyebrow,
    required this.title,
    this.description,
    this.compact = false,
  });

  final String eyebrow;
  final String title;
  final String? description;
  final bool compact;

  @override
  Widget build(BuildContext context) {
    if (compact) {
      return Text(title, style: Theme.of(context).textTheme.headlineSmall);
    }
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(eyebrow, style: SnText.eyebrow(context)),
        const SizedBox(height: SnSpace.sm),
        Text(title, style: Theme.of(context).textTheme.headlineSmall),
        if (description != null && description!.isNotEmpty) ...[
          const SizedBox(height: SnSpace.sm),
          Text(description!, style: Theme.of(context).textTheme.bodyMedium),
        ],
      ],
    );
  }
}

class _SectionHeading extends StatelessWidget {
  const _SectionHeading({required this.title, this.actionLabel, this.onAction});

  final String title;
  final String? actionLabel;
  final VoidCallback? onAction;

  @override
  Widget build(BuildContext context) {
    return Row(
      children: [
        Expanded(
          child: Text(title, style: Theme.of(context).textTheme.titleLarge),
        ),
        if (actionLabel != null && onAction != null)
          TextButton(onPressed: onAction, child: Text(actionLabel!)),
      ],
    );
  }
}

class _StepMarker extends StatelessWidget {
  const _StepMarker({required this.number, required this.label});

  final int number;
  final String label;

  @override
  Widget build(BuildContext context) {
    return Row(
      children: [
        CircleAvatar(
          radius: 14,
          backgroundColor: SnColors.soft,
          foregroundColor: SnColors.pressed,
          child: Text(
            '$number',
            style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w800),
          ),
        ),
        const SizedBox(width: SnSpace.sm),
        Text(label, style: Theme.of(context).textTheme.titleMedium),
      ],
    );
  }
}

class _FlowPanel extends StatelessWidget {
  const _FlowPanel({
    required this.step,
    required this.title,
    required this.body,
    required this.buttonLabel,
    required this.buttonKey,
    required this.onPressed,
  });

  final int step;
  final String title;
  final String body;
  final String buttonLabel;
  final Key buttonKey;
  final VoidCallback onPressed;

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        _StepMarker(number: step, label: 'Fixture walkthrough'),
        const SizedBox(height: SnSpace.md),
        SnCard(
          padding: const EdgeInsets.all(SnSpace.page),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(title, style: Theme.of(context).textTheme.titleLarge),
              const SizedBox(height: SnSpace.sm),
              Text(body, style: Theme.of(context).textTheme.bodyMedium),
              const SizedBox(height: SnSpace.lg),
              SnPressScale(
                child: FilledButton(
                  key: buttonKey,
                  onPressed: onPressed,
                  child: Text(buttonLabel),
                ),
              ),
            ],
          ),
        ),
      ],
    );
  }
}

class _AdditionRow extends StatelessWidget {
  const _AdditionRow({required this.addition});

  final FixtureAddition addition;

  @override
  Widget build(BuildContext context) {
    final mappedId = switch (addition.food.toLowerCase()) {
      'apple' => 'apple_raw',
      'bread' => 'bread_white',
      'rice' => 'rice_cooked',
      _ => addition.food.toLowerCase(),
    };
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 6),
      child: Row(
        children: [
          SnFoodVector(foodId: mappedId, size: 36),
          const SizedBox(width: SnSpace.md),
          Expanded(
            child: Text(
              addition.food,
              style: Theme.of(context).textTheme.titleMedium,
            ),
          ),
          Text(
            '${addition.grams} g',
            style: Theme.of(context).textTheme.titleMedium
                ?.copyWith(fontFeatures: SnText.tabular),
          ),
        ],
      ),
    );
  }
}

class _FixtureMealCard extends StatelessWidget {
  const _FixtureMealCard({required this.meal, this.compact = false});

  final FixtureMeal meal;
  final bool compact;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.only(bottom: SnSpace.md),
      child: SnCard(
        padding: EdgeInsets.all(compact ? SnSpace.lg : SnSpace.page),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Text(
                  'Fixture meal ${meal.number}',
                  style: Theme.of(context).textTheme.titleMedium,
                ),
                const Spacer(),
                const SnDemoBadge(label: 'DEMO'),
              ],
            ),
            const SizedBox(height: SnSpace.sm),
            ...meal.additions.map(
              (addition) => _AdditionRow(addition: addition),
            ),
            const SizedBox(height: SnSpace.sm),
            const Text(
              'Nutrition was not calculated.',
              style: TextStyle(
                color: SnColors.muted,
                fontSize: 12,
                fontWeight: FontWeight.w600,
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _ConnectionRow extends StatelessWidget {
  const _ConnectionRow({
    required this.icon,
    required this.title,
    required this.detail,
  });

  final IconData icon;
  final String title;
  final String detail;

  @override
  Widget build(BuildContext context) {
    return Row(
      children: [
        Container(
          width: 36,
          height: 36,
          decoration: BoxDecoration(
            color: SnColors.soft,
            borderRadius: BorderRadius.circular(11),
          ),
          child: Icon(icon, color: SnColors.pressed, size: 19),
        ),
        const SizedBox(width: SnSpace.md),
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(title, style: Theme.of(context).textTheme.titleMedium),
              const SizedBox(height: 2),
              Text(detail, style: Theme.of(context).textTheme.bodyMedium),
            ],
          ),
        ),
        const Icon(
          Icons.remove_circle_outline_rounded,
          color: SnColors.muted,
          size: 18,
        ),
      ],
    );
  }
}
