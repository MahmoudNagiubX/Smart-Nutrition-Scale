import 'package:flutter/material.dart';

import 'api_client.dart';
import 'connected_screens.dart';
import 'secure_token_vault.dart';

const _crimson = Color(0xFFC71932);
const _crimsonPressed = Color(0xFFA80E26);
const _warmBackground = Color(0xFFFFF9F6);
const _surface = Color(0xFFFFFFFF);
const _ink = Color(0xFF20212B);
const _muted = Color(0xFF63636F);
const _line = Color(0xFFE8E1DE);
const _softCrimson = Color(0xFFF9E9EC);

ThemeData _buildTheme() {
  final scheme =
      ColorScheme.fromSeed(
        seedColor: _crimson,
        brightness: Brightness.light,
      ).copyWith(
        primary: _crimson,
        onPrimary: Colors.white,
        secondary: _crimsonPressed,
        surface: _surface,
        onSurface: _ink,
        error: const Color(0xFFB42318),
      );

  return ThemeData(
    useMaterial3: true,
    colorScheme: scheme,
    scaffoldBackgroundColor: _warmBackground,
    fontFamily: 'Roboto',
    textTheme: const TextTheme(
      displaySmall: TextStyle(
        color: _ink,
        fontSize: 32,
        fontWeight: FontWeight.w700,
        height: 1.08,
        letterSpacing: -0.8,
      ),
      headlineSmall: TextStyle(
        color: _ink,
        fontSize: 24,
        fontWeight: FontWeight.w700,
        height: 1.15,
        letterSpacing: -0.35,
      ),
      titleLarge: TextStyle(
        color: _ink,
        fontSize: 18,
        fontWeight: FontWeight.w700,
        height: 1.25,
      ),
      titleMedium: TextStyle(
        color: _ink,
        fontSize: 15,
        fontWeight: FontWeight.w600,
        height: 1.3,
      ),
      bodyLarge: TextStyle(color: _ink, fontSize: 16, height: 1.45),
      bodyMedium: TextStyle(color: _muted, fontSize: 14, height: 1.45),
      labelLarge: TextStyle(fontSize: 14, fontWeight: FontWeight.w700),
    ),
    filledButtonTheme: FilledButtonThemeData(
      style: FilledButton.styleFrom(
        backgroundColor: _crimson,
        foregroundColor: Colors.white,
        disabledBackgroundColor: const Color(0xFFE5DADD),
        disabledForegroundColor: _muted,
        minimumSize: const Size.fromHeight(52),
        textStyle: const TextStyle(fontSize: 15, fontWeight: FontWeight.w700),
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16)),
      ),
    ),
    outlinedButtonTheme: OutlinedButtonThemeData(
      style: OutlinedButton.styleFrom(
        foregroundColor: _ink,
        side: const BorderSide(color: _line),
        minimumSize: const Size.fromHeight(50),
        textStyle: const TextStyle(fontSize: 14, fontWeight: FontWeight.w600),
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16)),
      ),
    ),
    inputDecorationTheme: InputDecorationTheme(
      filled: true,
      fillColor: const Color(0xFFFFFDFC),
      border: OutlineInputBorder(
        borderRadius: BorderRadius.circular(14),
        borderSide: const BorderSide(color: _line),
      ),
      enabledBorder: OutlineInputBorder(
        borderRadius: BorderRadius.circular(14),
        borderSide: const BorderSide(color: _line),
      ),
      focusedBorder: OutlineInputBorder(
        borderRadius: BorderRadius.circular(14),
        borderSide: const BorderSide(color: _crimson, width: 1.5),
      ),
      labelStyle: const TextStyle(color: _muted),
    ),
    navigationBarTheme: NavigationBarThemeData(
      height: 72,
      backgroundColor: _surface,
      indicatorColor: _softCrimson,
      labelTextStyle: WidgetStateProperty.resolveWith((states) {
        final selected = states.contains(WidgetState.selected);
        return TextStyle(
          color: selected ? _crimsonPressed : _muted,
          fontSize: 11,
          fontWeight: selected ? FontWeight.w700 : FontWeight.w500,
        );
      }),
      iconTheme: WidgetStateProperty.resolveWith((states) {
        final selected = states.contains(WidgetState.selected);
        return IconThemeData(
          color: selected ? _crimsonPressed : _muted,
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
  SmartNutriApp({super.key, SmartNutriApi? api, String? defaultApiEndpoint})
    : api =
          api ??
          SmartNutriApiClient(
            tokenVault: const AndroidSecureTokenVault(),
            allowInsecureLoopbackTest: const bool.fromEnvironment(
              'SMARTNUTRI_ALLOW_LOOPBACK_TEST',
              defaultValue: false,
            ),
          ),
      defaultApiEndpoint =
          defaultApiEndpoint ??
          const String.fromEnvironment('SMARTNUTRI_API_URL', defaultValue: '');

  final SmartNutriApi api;
  final String defaultApiEndpoint;

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'SmartNutri',
      debugShowCheckedModeBanner: false,
      theme: _buildTheme(),
      home: SmartNutriLanding(
        api: api,
        defaultEndpoint: defaultApiEndpoint,
        buildFixturePreview: (onExit) => SmartNutriShell(onExitPreview: onExit),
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
        onStartFixture: _startFixtureFlow,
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
              child: IndexedStack(index: _selectedTab, children: screens),
            ),
          ],
        ),
      ),
      bottomNavigationBar: NavigationBar(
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
      padding: const EdgeInsets.fromLTRB(20, 14, 20, 14),
      decoration: const BoxDecoration(
        color: _warmBackground,
        border: Border(bottom: BorderSide(color: _line)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              const _PlateMark(size: 32),
              const SizedBox(width: 10),
              Expanded(
                child: Text(
                  'SmartNutri',
                  style: Theme.of(context).textTheme.titleLarge
                      ?.copyWith(fontSize: 19, letterSpacing: -0.35),
                ),
              ),
              const _StatusPill(
                label: 'LOCAL PREVIEW',
                color: _muted,
                background: Color(0xFFF0ECEA),
              ),
            ],
          ),
          if (fixtureMode) ...[
            const SizedBox(height: 12),
            Container(
              width: double.infinity,
              padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 9),
              decoration: BoxDecoration(
                color: _softCrimson,
                borderRadius: BorderRadius.circular(12),
              ),
              child: const Row(
                children: [
                  Icon(
                    Icons.science_outlined,
                    size: 16,
                    color: _crimsonPressed,
                  ),
                  SizedBox(width: 8),
                  Expanded(
                    child: Text(
                      'DEMO MODE · manual fixture values only',
                      style: TextStyle(
                        color: _crimsonPressed,
                        fontSize: 11,
                        fontWeight: FontWeight.w800,
                        letterSpacing: 0.35,
                      ),
                    ),
                  ),
                ],
              ),
            ),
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
    return ListView(
      padding: const EdgeInsets.fromLTRB(20, 24, 20, 28),
      children: [
        const _PageHeading(
          eyebrow: 'YOUR DAY',
          title: 'A clearer view\nof every meal.',
          description: 'Food events and nutrition will appear here after the local service is connected.',
        ),
        const SizedBox(height: 22),
        _Surface(
          child: Row(
            children: [
              const _PlateMark(size: 98),
              const SizedBox(width: 18),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    _StatusPill(
                      label: fixtureMode
                          ? 'FIXTURE PREVIEW'
                          : 'LIVE DATA UNAVAILABLE',
                      color: fixtureMode ? _crimsonPressed : _muted,
                      background: fixtureMode
                          ? _softCrimson
                          : const Color(0xFFF0ECEA),
                    ),
                    const SizedBox(height: 10),
                    Text(
                      fixtureMode && meals.isNotEmpty
                          ? '${meals.length} fixture ${meals.length == 1 ? 'meal' : 'meals'}'
                          : 'No meal recorded',
                      style: Theme.of(context).textTheme.titleLarge,
                    ),
                    const SizedBox(height: 5),
                    Text(
                      fixtureMode
                          ? 'Preview entries stay separate from any real diary.'
                          : 'No camera, scale, or account data is shown in this preview.',
                      style: Theme.of(context).textTheme.bodyMedium,
                    ),
                  ],
                ),
              ),
            ],
          ),
        ),
        const SizedBox(height: 16),
        if (fixtureMode && meals.isNotEmpty) ...[
          _SectionHeading(
            title: 'Fixture entries',
            actionLabel: 'Open diary',
            onAction: onOpenDiary,
          ),
          const SizedBox(height: 10),
          ...meals.map((meal) => _FixtureMealCard(meal: meal, compact: true)),
          const SizedBox(height: 6),
          OutlinedButton.icon(
            key: const ValueKey('another-fixture-from-today'),
            onPressed: onStartFixture,
            icon: const Icon(Icons.add_rounded),
            label: const Text('Add another fixture meal'),
          ),
        ] else ...[
          _SectionHeading(title: 'Start with a real connection'),
          const SizedBox(height: 10),
          _InformationPanel(
            icon: Icons.link_off_rounded,
            title: 'The local service is not connected',
            body: 'Live scanning is unavailable. You can explore the session flow using manual fixture values.',
          ),
          const SizedBox(height: 14),
          FilledButton.icon(
            key: const ValueKey('fixture-preview-from-today'),
            onPressed: onStartFixture,
            icon: const Icon(Icons.play_circle_outline_rounded),
            label: const Text('Preview the fixture flow'),
          ),
        ],
      ],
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
    return ListView(
      padding: const EdgeInsets.fromLTRB(20, 24, 20, 28),
      children: [
        _PageHeading(
          eyebrow: widget.fixtureMode ? 'FIXTURE SESSION' : 'LIVE SESSION',
          title: widget.fixtureMode
              ? 'Walk through\na meal session.'
              : 'Scan a meal.',
          description: widget.fixtureMode
              ? 'This walkthrough is in memory and uses no device readings.'
              : 'A camera, scale, and local backend session are required for live use.',
        ),
        const SizedBox(height: 22),
        if (!widget.fixtureMode)
          _liveUnavailable(context)
        else
          _fixtureFlow(context),
      ],
    );
  }

  Widget _liveUnavailable(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        const _InformationPanel(
          icon: Icons.sensors_off_rounded,
          title: 'Live session unavailable',
          body: 'This app build has no API connection. It has not read from a camera or scale.',
        ),
        const SizedBox(height: 14),
        FilledButton.icon(
          key: const ValueKey('fixture-preview'),
          onPressed: widget.onStartFixture,
          icon: const Icon(Icons.science_outlined),
          label: const Text('Use the fixture walkthrough'),
        ),
      ],
    );
  }

  Widget _fixtureFlow(BuildContext context) {
    if (widget.step == 0) {
      return _FlowPanel(
        step: 1,
        title: 'Begin a fixture session',
        body: 'The next steps are manual inputs for UI review. No camera inference, hardware tare, or scale reading occurs.',
        buttonLabel: 'Start fixture session',
        buttonKey: const ValueKey('begin-fixture-flow'),
        onPressed: widget.onStartFlow,
      );
    }
    if (widget.step == 1) {
      return _FlowPanel(
        step: 2,
        title: 'Acknowledge a virtual tare',
        body: 'This only advances the fixture walkthrough. It sends no tare command to a device.',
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
        const SizedBox(height: 12),
        _Surface(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Text(
                'Add a food event',
                style: Theme.of(context).textTheme.titleLarge,
              ),
              const SizedBox(height: 6),
              Text(
                'Choose a demo label and type a sample mass. This is not a model prediction or sensor value.',
                style: Theme.of(context).textTheme.bodyMedium,
              ),
              const SizedBox(height: 18),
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
              const SizedBox(height: 12),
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
                const SizedBox(height: 8),
                Text(
                  _entryError!,
                  style: TextStyle(color: Theme.of(context).colorScheme.error),
                ),
              ],
              const SizedBox(height: 14),
              OutlinedButton.icon(
                key: const ValueKey('add-fixture-event'),
                onPressed: _addEvent,
                icon: const Icon(Icons.add_rounded),
                label: const Text('Add fixture event'),
              ),
              if (widget.additions.isNotEmpty) ...[
                const SizedBox(height: 14),
                const Divider(color: _line),
                ...widget.additions.map(
                  (entry) => _AdditionRow(addition: entry),
                ),
                const SizedBox(height: 8),
                FilledButton(
                  key: const ValueKey('review-fixture-meal'),
                  onPressed: widget.onReview,
                  child: const Text('Review fixture meal'),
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
        const SizedBox(height: 12),
        _Surface(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                'Fixture meal',
                style: Theme.of(context).textTheme.titleLarge,
              ),
              const SizedBox(height: 12),
              ...widget.additions.map((entry) => _AdditionRow(addition: entry)),
              const SizedBox(height: 12),
              const _NoticeLine(
                icon: Icons.info_outline_rounded,
                text: 'Nutrition is not calculated in fixture mode.',
              ),
              const SizedBox(height: 16),
              FilledButton.icon(
                key: const ValueKey('save-fixture-meal'),
                onPressed: widget.onSave,
                icon: const Icon(Icons.bookmark_add_outlined),
                label: const Text('Save to fixture diary'),
              ),
            ],
          ),
        ),
      ],
    );
  }

  Widget _savedPanel(BuildContext context) {
    return _Surface(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          const _StatusPill(
            label: 'SAVED IN MEMORY',
            color: _crimsonPressed,
            background: _softCrimson,
          ),
          const SizedBox(height: 12),
          Text(
            'Fixture meal saved',
            style: Theme.of(context).textTheme.titleLarge,
          ),
          const SizedBox(height: 6),
          Text(
            'It is visible in the fixture diary for this app run only. No nutrition or hardware data was generated.',
            style: Theme.of(context).textTheme.bodyMedium,
          ),
          const SizedBox(height: 16),
          FilledButton.icon(
            key: const ValueKey('start-another-fixture'),
            onPressed: widget.onStartAnother,
            icon: const Icon(Icons.add_rounded),
            label: const Text('Start another fixture session'),
          ),
        ],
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
    return ListView(
      padding: const EdgeInsets.fromLTRB(20, 24, 20, 28),
      children: [
        const _PageHeading(
          eyebrow: 'MEAL HISTORY',
          title: 'Your diary.',
          description: 'Saved meals belong to your account and local service.',
        ),
        const SizedBox(height: 22),
        if (!fixtureMode || meals.isEmpty)
          const _InformationPanel(
            icon: Icons.menu_book_outlined,
            title: 'No saved meals',
            body: 'This preview has no connected account or live diary. Fixture entries appear here only while demo mode is on.',
          )
        else ...[
          const _NoticeLine(
            icon: Icons.science_outlined,
            text: 'Every item below is fixture data stored in memory only.',
          ),
          const SizedBox(height: 14),
          ...meals.reversed.map((meal) => _FixtureMealCard(meal: meal)),
        ],
      ],
    );
  }
}

class ProfileScreen extends StatelessWidget {
  const ProfileScreen({
    required this.fixtureMode,
    required this.onStartFixture,
    required this.onResetFixtureData,
    this.onExitPreview,
    super.key,
  });

  final bool fixtureMode;
  final VoidCallback onStartFixture;
  final VoidCallback onResetFixtureData;
  final VoidCallback? onExitPreview;

  @override
  Widget build(BuildContext context) {
    return ListView(
      padding: const EdgeInsets.fromLTRB(20, 24, 20, 28),
      children: [
        const _PageHeading(
          eyebrow: 'SETUP',
          title: 'Your system.',
          description: 'Connection status is supplied by the local backend in a live build.',
        ),
        const SizedBox(height: 22),
        _Surface(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                'Devices and service',
                style: Theme.of(context).textTheme.titleLarge,
              ),
              const SizedBox(height: 14),
              const _ConnectionRow(
                icon: Icons.hub_outlined,
                title: 'Local service',
                detail: 'Not connected by this app build',
              ),
              const Divider(height: 22, color: _line),
              const _ConnectionRow(
                icon: Icons.camera_alt_outlined,
                title: 'Camera',
                detail: 'No capture source configured',
              ),
              const Divider(height: 22, color: _line),
              const _ConnectionRow(
                icon: Icons.scale_outlined,
                title: 'Scale',
                detail: 'No scale source configured',
              ),
            ],
          ),
        ),
        const SizedBox(height: 16),
        _InformationPanel(
          icon: Icons.shield_outlined,
          title: fixtureMode
              ? 'Fixture values stay in memory'
              : 'Local app preview',
          body: fixtureMode
              ? 'Food labels and sample grams are manually entered. Closing the app clears them.'
              : 'This build has no account, network client, camera capture, or scale connection.',
        ),
        const SizedBox(height: 14),
        if (!fixtureMode)
          OutlinedButton.icon(
            key: const ValueKey('fixture-preview-from-profile'),
            onPressed: onStartFixture,
            icon: const Icon(Icons.science_outlined),
            label: const Text('Open fixture walkthrough'),
          )
        else
          OutlinedButton.icon(
            key: const ValueKey('reset-fixture-data'),
            onPressed: onResetFixtureData,
            icon: const Icon(Icons.restart_alt_rounded),
            label: const Text('Reset fixture preview'),
          ),
        if (onExitPreview != null) ...[
          const SizedBox(height: 8),
          OutlinedButton.icon(
            key: const ValueKey('return-to-service-setup'),
            onPressed: onExitPreview,
            icon: const Icon(Icons.arrow_back_rounded),
            label: const Text('Return to service setup'),
          ),
        ],
      ],
    );
  }
}

class _PageHeading extends StatelessWidget {
  const _PageHeading({
    required this.eyebrow,
    required this.title,
    required this.description,
  });

  final String eyebrow;
  final String title;
  final String description;

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(
          eyebrow,
          style: const TextStyle(
            color: _crimsonPressed,
            fontSize: 11,
            fontWeight: FontWeight.w800,
            letterSpacing: 1.25,
          ),
        ),
        const SizedBox(height: 9),
        Text(title, style: Theme.of(context).textTheme.displaySmall),
        const SizedBox(height: 9),
        Text(description, style: Theme.of(context).textTheme.bodyMedium),
      ],
    );
  }
}

class _Surface extends StatelessWidget {
  const _Surface({
    required this.child,
    this.padding = const EdgeInsets.all(18),
  });

  final Widget child;
  final EdgeInsetsGeometry padding;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: padding,
      decoration: BoxDecoration(
        color: _surface,
        borderRadius: BorderRadius.circular(22),
        border: Border.all(color: _line),
        boxShadow: const [
          BoxShadow(
            color: Color(0x0A381D20),
            blurRadius: 18,
            offset: Offset(0, 6),
          ),
        ],
      ),
      child: child,
    );
  }
}

class _InformationPanel extends StatelessWidget {
  const _InformationPanel({
    required this.icon,
    required this.title,
    required this.body,
  });

  final IconData icon;
  final String title;
  final String body;

  @override
  Widget build(BuildContext context) {
    return _Surface(
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Container(
            width: 40,
            height: 40,
            decoration: BoxDecoration(
              color: _softCrimson,
              borderRadius: BorderRadius.circular(13),
            ),
            child: Icon(icon, color: _crimsonPressed, size: 21),
          ),
          const SizedBox(width: 13),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(title, style: Theme.of(context).textTheme.titleMedium),
                const SizedBox(height: 5),
                Text(body, style: Theme.of(context).textTheme.bodyMedium),
              ],
            ),
          ),
        ],
      ),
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

class _StatusPill extends StatelessWidget {
  const _StatusPill({
    required this.label,
    required this.color,
    required this.background,
  });

  final String label;
  final Color color;
  final Color background;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 9, vertical: 6),
      decoration: BoxDecoration(
        color: background,
        borderRadius: BorderRadius.circular(999),
      ),
      child: Text(
        label,
        maxLines: 1,
        overflow: TextOverflow.ellipsis,
        style: TextStyle(
          fontSize: 9,
          fontWeight: FontWeight.w800,
          color: color,
          letterSpacing: 0.45,
        ),
      ),
    );
  }
}

class _PlateMark extends StatelessWidget {
  const _PlateMark({required this.size});

  final double size;

  @override
  Widget build(BuildContext context) {
    return SizedBox.square(
      dimension: size,
      child: CustomPaint(painter: _PlatePainter()),
    );
  }
}

class _PlatePainter extends CustomPainter {
  @override
  void paint(Canvas canvas, Size size) {
    final center = Offset(size.width / 2, size.height / 2);
    final radius = size.shortestSide / 2;
    final base = Paint()..color = const Color(0xFFF9E9EC);
    final outer = Paint()
      ..color = _crimson
      ..style = PaintingStyle.stroke
      ..strokeWidth = size.width * 0.055;
    final inner = Paint()
      ..color = const Color(0xFFD98D99)
      ..style = PaintingStyle.stroke
      ..strokeWidth = size.width * 0.035;
    canvas.drawCircle(center, radius * 0.94, base);
    canvas.drawCircle(center, radius * 0.79, outer);
    canvas.drawCircle(center, radius * 0.59, inner);
    canvas.drawCircle(center, radius * 0.38, Paint()..color = Colors.white);
  }

  @override
  bool shouldRepaint(covariant CustomPainter oldDelegate) => false;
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
          backgroundColor: _softCrimson,
          foregroundColor: _crimsonPressed,
          child: Text(
            '$number',
            style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w800),
          ),
        ),
        const SizedBox(width: 9),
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
        const SizedBox(height: 12),
        _Surface(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(title, style: Theme.of(context).textTheme.titleLarge),
              const SizedBox(height: 7),
              Text(body, style: Theme.of(context).textTheme.bodyMedium),
              const SizedBox(height: 16),
              FilledButton(
                key: buttonKey,
                onPressed: onPressed,
                child: Text(buttonLabel),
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
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 6),
      child: Row(
        children: [
          const Icon(
            Icons.restaurant_outlined,
            color: _crimsonPressed,
            size: 19,
          ),
          const SizedBox(width: 9),
          Expanded(
            child: Text(
              addition.food,
              style: Theme.of(context).textTheme.titleMedium,
            ),
          ),
          Text(
            '${addition.grams} g',
            style: Theme.of(context).textTheme.titleMedium,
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
      padding: const EdgeInsets.only(bottom: 12),
      child: _Surface(
        padding: EdgeInsets.all(compact ? 14 : 18),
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
                const _StatusPill(
                  label: 'DEMO',
                  color: _crimsonPressed,
                  background: _softCrimson,
                ),
              ],
            ),
            const SizedBox(height: 8),
            ...meal.additions.map(
              (addition) => _AdditionRow(addition: addition),
            ),
            const SizedBox(height: 8),
            const Text(
              'Nutrition was not calculated.',
              style: TextStyle(
                color: _muted,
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
        Icon(icon, color: _crimsonPressed, size: 21),
        const SizedBox(width: 11),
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
          color: _muted,
          size: 18,
        ),
      ],
    );
  }
}

class _NoticeLine extends StatelessWidget {
  const _NoticeLine({required this.icon, required this.text});

  final IconData icon;
  final String text;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 11),
      decoration: BoxDecoration(
        color: _softCrimson,
        borderRadius: BorderRadius.circular(13),
      ),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Icon(icon, size: 18, color: _crimsonPressed),
          const SizedBox(width: 8),
          Expanded(
            child: Text(
              text,
              style: const TextStyle(
                color: _crimsonPressed,
                fontSize: 12,
                height: 1.4,
                fontWeight: FontWeight.w600,
              ),
            ),
          ),
        ],
      ),
    );
  }
}
