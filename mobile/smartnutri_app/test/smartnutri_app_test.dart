import 'dart:async';

import 'package:smartnutri_app/src/connected_screens.dart';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:smartnutri_app/src/smartnutri_app.dart';
import 'package:smartnutri_app/src/api_client.dart';
import 'package:smartnutri_app/src/api_models.dart';
import 'package:smartnutri_app/src/sn_artwork.dart';
import 'package:smartnutri_app/src/sn_components.dart';

Future<void> _tapVisible(WidgetTester tester, Key key) async {
  final target = find.byKey(key);
  await tester.scrollUntilVisible(
    target,
    200,
    scrollable: find.byType(Scrollable).first,
    maxScrolls: 12,
  );
  await tester.pumpAndSettle();
  await tester.tap(target);
  await tester.pumpAndSettle();
}

Future<void> _tapVisibleAndPump(WidgetTester tester, Key key) async {
  final target = find.byKey(key);
  await tester.scrollUntilVisible(
    target,
    200,
    scrollable: find.byType(Scrollable).first,
    maxScrolls: 12,
  );
  await tester.pumpAndSettle();
  await tester.tap(target);
  await tester.pump();
  await tester.pump(const Duration(milliseconds: 100));
}

class _HardwareApi extends _FakeApi {
  _HardwareApi({this.weightAfterTareG = 0});

  final double weightAfterTareG;
  final commands = <String>[];
  @override
  Future<ServiceHealth> health() async => const ServiceHealth(
    api: 'available',
    mode: 'production',
    camera: 'configured',
    scale: 'ready',
    detector: 'ready',
  );
  @override
  Future<LiveResult> liveScan(String action, {String? sessionId}) async {
    commands.add(action);
    final start = action == 'start';
    final result = action == 'hands_clear';
    activeSession = _liveSession(
      revision: start
          ? 1
          : result
          ? 3
          : 2,
      netMassG: result
          ? 50
          : action == 'tare_empty'
          ? weightAfterTareG
          : 0,
      status: start ? 'awaiting_tare' : 'ready',
      attributedMassG: result ? {'strawberry_raw': 50} : {},
      nutrientTotals: result ? {'energy_kcal': 16} : {},
    );
    return (
      session: activeSession!,
      phase: start
          ? 'idle'
          : result
          ? 'review'
          : 'confirm',
    );
  }
}

void main() {
  testWidgets('connected tabs fit a narrow phone with large text', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(320, 710);
    tester.view.devicePixelRatio = 1;
    tester.platformDispatcher.textScaleFactorTestValue = 1.6;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    addTearDown(tester.platformDispatcher.clearTextScaleFactorTestValue);
    final api = _FakeApi()
      ..activeSession = _liveSession(revision: 3, netMassG: 230)
      ..diaryMeal = _savedMeal();
    await tester.pumpWidget(
      MaterialApp(
        home: ConnectedSmartNutriShell(
          api: api,
          user: const ApiUser(
            userId: 'user-1',
            email: 'qa@example.test',
            displayName: 'Alexandria',
          ),
          onLogout: () async {},
        ),
      ),
    );
    await tester.pumpAndSettle();
    expect(tester.takeException(), isNull, reason: 'Today');
    for (final tab in ['scan', 'diary', 'profile', 'today']) {
      await tester.tap(find.byKey(ValueKey('connected-$tab-tab')));
      await tester.pumpAndSettle();
      expect(tester.takeException(), isNull, reason: tab);
    }
  });

  testWidgets('live tare requires a tap and presents a measured result', (
    tester,
  ) async {
    final api = _HardwareApi();
    await tester.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: ConnectedScanScreen(api: api, onSaved: () {}),
        ),
      ),
    );
    await tester.pumpAndSettle();
    expect(api.commands, isEmpty);
    await _tapVisible(tester, const ValueKey('live-start'));
    expect(api.commands, ['start']);
    await tester.tap(find.byKey(const ValueKey('live-tare_empty')));
    await tester.pump();
    await tester.pump(const Duration(milliseconds: 300));
    expect(api.commands, ['start', 'tare_empty']);
    await tester.tap(find.byKey(const ValueKey('live-hands_clear')));
    await tester.pumpAndSettle();
    expect(api.commands, ['start', 'tare_empty', 'hands_clear']);
    expect(find.textContaining('Strawberry'), findsWidgets);
    expect(tester.takeException(), isNull);
  });

  testWidgets('live weight display suppresses zero noise within 0.3 g', (
    tester,
  ) async {
    final api = _HardwareApi(weightAfterTareG: 0.2);
    await tester.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: ConnectedScanScreen(api: api, onSaved: () {}),
        ),
      ),
    );
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const ValueKey('live-start')));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const ValueKey('live-tare_empty')));
    await tester.pump();
    api.sessionUpdates.add(
      SessionUpdate(
        type: 'weight',
        revision: 2,
        weight: LiveWeightUpdate(
          state: 'ready',
          weight: LiveScaleWeight(
            calibratedGrams: 0.2,
            stabilityState: 'stable',
            tareStatus: 'tared',
            bootId: 'boot-hw',
            sequence: 1,
            hostReceivedAt: DateTime.utc(2026, 12, 13, 18, 0, 1),
          ),
        ),
      ),
    );
    await tester.pump(const Duration(milliseconds: 300));
    expect(find.text('0 g'), findsOneWidget);
    await tester.pumpWidget(const SizedBox());
    await api.sessionUpdates.close();
    expect(tester.takeException(), isNull);
  });

  testWidgets('live weight display preserves significant negative readings', (
    tester,
  ) async {
    final api = _HardwareApi(weightAfterTareG: -0.8);
    await tester.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: ConnectedScanScreen(api: api, onSaved: () {}),
        ),
      ),
    );
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const ValueKey('live-start')));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const ValueKey('live-tare_empty')));
    await tester.pump();
    api.sessionUpdates.add(
      SessionUpdate(
        type: 'weight',
        revision: 2,
        weight: LiveWeightUpdate(
          state: 'ready',
          weight: LiveScaleWeight(
            calibratedGrams: -0.8,
            stabilityState: 'stable',
            tareStatus: 'tared',
            bootId: 'boot-hw',
            sequence: 1,
            hostReceivedAt: DateTime.utc(2026, 12, 13, 18, 0, 1),
          ),
        ),
      ),
    );
    await tester.pump(const Duration(milliseconds: 300));
    expect(find.text('-0.8 g'), findsOneWidget);
    await tester.pumpWidget(const SizedBox());
    await api.sessionUpdates.close();
    expect(tester.takeException(), isNull);
  });

  testWidgets('live weight stream updates signed grams, expires after 1.5s, and rejects duplicates', (
    tester,
  ) async {
    final api = _HardwareApi(weightAfterTareG: 99);
    await tester.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: ConnectedScanScreen(api: api, onSaved: () {}),
        ),
      ),
    );
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const ValueKey('live-start')));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const ValueKey('live-tare_empty')));
    await tester.pumpAndSettle();

    // Before first weight event: never substitute netMassG or manufacture zero.
    expect(find.text('Waiting for live weight'), findsOneWidget);
    expect(find.text('99 g'), findsNothing);
    expect(find.text('0 g'), findsNothing);

    SessionUpdate weightMsg({
      required int revision,
      required String state,
      double? grams,
      String stabilityState = 'stable',
      String bootId = 'boot-1',
      int sequence = 1,
    }) => SessionUpdate(
      type: 'weight',
      revision: revision,
      weight: LiveWeightUpdate(
        state: state,
        weight: grams == null
            ? null
            : LiveScaleWeight(
                calibratedGrams: grams,
                stabilityState: stabilityState,
                tareStatus: 'tared',
                bootId: bootId,
                sequence: sequence,
                hostReceivedAt: DateTime.utc(2026, 12, 13, 18, 0, sequence),
              ),
      ),
    );

    // Warming and unstable readings keep displaying fresh signed/deadband grams
    // alongside an explicit non-ready status until stability_state is stable.
    api.sessionUpdates.add(
      weightMsg(
        revision: 2,
        state: 'ready',
        grams: 0.2,
        stabilityState: 'warming',
        sequence: 1,
      ),
    );
    await tester.pumpAndSettle();
    expect(find.text('0 g'), findsOneWidget);
    expect(find.text('Stabilizing'), findsOneWidget);
    expect(find.text('Scale ready'), findsNothing);

    api.sessionUpdates.add(
      weightMsg(
        revision: 2,
        state: 'ready',
        grams: -1.4,
        stabilityState: 'unstable',
        sequence: 2,
      ),
    );
    await tester.pumpAndSettle();
    expect(find.text('-1.4 g'), findsOneWidget);
    expect(find.text('Unstable weight'), findsOneWidget);
    expect(find.text('Stabilizing'), findsNothing);
    expect(find.text('Scale ready'), findsNothing);

    api.sessionUpdates.add(
      weightMsg(revision: 2, state: 'ready', grams: 142.6, sequence: 3),
    );
    await tester.pumpAndSettle();
    expect(find.text('142.6 g'), findsOneWidget);
    expect(find.text('Waiting for live weight'), findsNothing);
    expect(find.text('Stabilizing'), findsNothing);
    expect(find.text('Unstable weight'), findsNothing);

    // Near-zero tolerance applies on display without dropping negative values.
    api.sessionUpdates.add(
      weightMsg(revision: 2, state: 'ready', grams: 0.2, sequence: 4),
    );
    await tester.pumpAndSettle();
    expect(find.text('0 g'), findsOneWidget);

    api.sessionUpdates.add(
      weightMsg(revision: 2, state: 'ready', grams: -0.8, sequence: 5),
    );
    await tester.pumpAndSettle();
    expect(find.text('-0.8 g'), findsOneWidget);

    // Stale revision, duplicate sequence, and out-of-order sequence are ignored.
    api.sessionUpdates.add(
      weightMsg(revision: 1, state: 'ready', grams: 999.0, sequence: 99),
    );
    api.sessionUpdates.add(
      weightMsg(revision: 2, state: 'ready', grams: 777.0, sequence: 5),
    );
    api.sessionUpdates.add(
      weightMsg(revision: 2, state: 'ready', grams: 888.0, sequence: 4),
    );
    await tester.pumpAndSettle();
    expect(find.text('-0.8 g'), findsOneWidget);
    expect(find.text('999 g'), findsNothing);
    expect(find.text('777 g'), findsNothing);
    expect(find.text('888 g'), findsNothing);

    // Freshness expiry after 1.5s clears the reading without resetting sequence tracking.
    await tester.pump(const Duration(milliseconds: 1600));
    await tester.pumpAndSettle();
    expect(find.text('-0.8 g'), findsNothing);
    expect(find.text('0 g'), findsNothing);
    expect(find.text('Waiting for live weight'), findsOneWidget);

    // Duplicate sequence after expiry is still rejected for the same boot_id.
    api.sessionUpdates.add(
      weightMsg(revision: 2, state: 'ready', grams: 555.0, sequence: 5),
    );
    await tester.pumpAndSettle();
    expect(find.text('555 g'), findsNothing);
    expect(find.text('Waiting for live weight'), findsOneWidget);

    // New boot_id resets sequence tracking and recovers.
    api.sessionUpdates.add(
      weightMsg(
        revision: 2,
        state: 'ready',
        grams: 41.2,
        bootId: 'boot-2',
        sequence: 1,
      ),
    );
    await tester.pumpAndSettle();
    expect(find.text('41.2 g'), findsOneWidget);

    for (final (state, expectedTitle) in const [
      ('offline', 'Scale offline'),
      ('calibration_required', 'Calibration required'),
      ('not_configured', 'Scale not configured'),
    ]) {
      api.sessionUpdates.add(weightMsg(revision: 2, state: state));
      await tester.pumpAndSettle();
      expect(find.text('41.2 g'), findsNothing);
      expect(find.text('0 g'), findsNothing);
      expect(find.text(expectedTitle), findsOneWidget);
    }

    // Recovers when stream returns ready with next sequence.
    api.sessionUpdates.add(
      weightMsg(
        revision: 2,
        state: 'ready',
        grams: 64.5,
        bootId: 'boot-2',
        sequence: 2,
      ),
    );
    await tester.pumpAndSettle();
    expect(find.text('64.5 g'), findsOneWidget);
    expect(find.text('Scale not configured'), findsNothing);

    await tester.pumpWidget(const SizedBox());
    await api.sessionUpdates.close();
    expect(tester.takeException(), isNull);
  });
  testWidgets('welcome routes into a validated create-account flow', (
    tester,
  ) async {
    final api = _FakeApi();
    await tester.pumpWidget(
      SmartNutriApp(
        key: UniqueKey(),
        api: api,
        defaultApiEndpoint: 'https://smartnutri.test',
      ),
    );

    expect(find.text('Your plate, understood.'), findsOneWidget);
    expect(find.byType(SnWelcomeIllustration), findsOneWidget);
    expect(
      find.image(const AssetImage('assets/scale/scale_model_preview.png')),
      findsNothing,
    );
    await _tapVisible(tester, const ValueKey('welcome-get-started'));
    expect(find.text('Create your account'), findsOneWidget);

    await tester.enterText(
      find.byKey(const ValueKey('account-display-name')),
      '  Karim Nagiub  ',
    );
    await tester.enterText(
      find.byKey(const ValueKey('account-email')),
      'karim@example.com',
    );
    await tester.enterText(
      find.byKey(const ValueKey('account-password')),
      'correct horse battery staple',
    );
    await tester.enterText(
      find.byKey(const ValueKey('account-password-confirm')),
      'a different password',
    );
    await _tapVisible(tester, const ValueKey('create-account-submit'));
    expect(find.text('Passwords do not match.'), findsOneWidget);
    expect(api.registrationCount, 0);

    await tester.enterText(
      find.byKey(const ValueKey('account-password-confirm')),
      'correct horse battery staple',
    );
    await _tapVisible(tester, const ValueKey('create-account-submit'));
    expect(api.registrationCount, 1);
    expect(api.registeredDisplayName, 'Karim Nagiub');
    expect(
      find.text('If registration can be completed, sign in to continue.'),
      findsOneWidget,
    );
  });

  testWidgets('sign-in password visibility follows its control', (
    tester,
  ) async {
    await tester.pumpWidget(SmartNutriApp(key: UniqueKey(), api: _FakeApi()));
    await _tapVisible(tester, const ValueKey('welcome-sign-in'));

    expect(find.byTooltip('Show password'), findsOneWidget);
    await _tapVisible(tester, const ValueKey('toggle-password-visibility'));
    expect(find.byTooltip('Hide password'), findsOneWidget);
  });

  testWidgets('connection check reports the backend model readiness', (
    tester,
  ) async {
    await tester.pumpWidget(SmartNutriApp(key: UniqueKey(), api: _FakeApi()));
    await _tapVisible(tester, const ValueKey('welcome-connection-settings'));
    await tester.tap(find.byKey(const ValueKey('test-service-connection')));
    await tester.pumpAndSettle();

    expect(
      find.text(
        'Connected to the local service. Scale not configured. Camera: not_configured; detector: model_not_ready.',
      ),
      findsOneWidget,
    );
  });

  testWidgets(
    'connection settings toggle reflects restored LAN HTTP opt-in and persists opt-out',
    (tester) async {
      final vault = _WidgetMemoryVault()..lanDemoEnabled = true;
      final api = SmartNutriApiClient(
        tokenVault: vault,
        allowInsecureLanDemo: true,
      );
      addTearDown(api.close);

      await tester.pumpWidget(SmartNutriApp(key: UniqueKey(), api: api));
      await tester.pumpAndSettle();

      await _tapVisible(tester, const ValueKey('welcome-connection-settings'));
      await tester.pumpAndSettle();

      final toggle = find.byKey(const ValueKey('lan-demo-http-toggle'));
      expect(toggle, findsOneWidget);
      expect(tester.widget<SwitchListTile>(toggle).value, isTrue);

      await tester.tap(toggle);
      await tester.pumpAndSettle();

      expect(tester.widget<SwitchListTile>(toggle).value, isFalse);
      expect(api.lanDemoHttpEnabled, isFalse);
      expect(vault.lanDemoEnabled, isFalse);
    },
  );

  testWidgets(
    'connected scan follows service revisions and saves in the account timezone',
    (tester) async {
      final api = _FakeApi()
        ..activeSession = _liveSession(
          revision: 2,
          netMassG: 100,
          ingredients: const {
            'apple': MealIngredient(
              foodId: 'apple',
              massG: 100,
              nutritionVersion: 'fixture-v1',
              source: 'fixture',
              sourceRecordId: 'fixture:apple',
              nutrientsPer100G: {
                'energy_kcal': 52,
                'protein_g': 0.3,
                'carbohydrate_g': 13.8,
                'fat_g': 0.2,
                'fiber_g': 2.4,
                'sugar_g': 10.4,
                'sodium_mg': 1,
              },
              nutrientsTotal: {
                'energy_kcal': 52,
                'protein_g': 0.3,
                'carbohydrate_g': 13.8,
                'fat_g': 0.2,
                'fiber_g': 2.4,
                'sugar_g': 10.4,
                'sodium_mg': 1,
              },
            ),
          },
          nutrientTotals: const {
            'energy_kcal': 52,
            'protein_g': 0.3,
            'carbohydrate_g': 13.8,
            'fat_g': 0.2,
            'fiber_g': 2.4,
            'sugar_g': 10.4,
            'sodium_mg': 1,
          },
          nutritionComplete: true,
        )
        ..timezoneName = 'America/New_York';
      await tester.pumpWidget(
        SmartNutriApp(
          key: UniqueKey(),
          api: api,
          defaultApiEndpoint: 'https://smartnutri.test',
        ),
      );
      await _tapVisible(tester, const ValueKey('welcome-sign-in'));
      await tester.enterText(
        find.byKey(const ValueKey('account-email')),
        'owner@example.com',
      );
      await tester.enterText(
        find.byKey(const ValueKey('account-password')),
        'correct horse battery staple',
      );
      await _tapVisible(tester, const ValueKey('sign-in'));
      await _tapVisible(tester, const ValueKey('connected-scan-tab'));
      expect(find.text('Waiting for live weight'), findsOneWidget);
      expect(find.byKey(const ValueKey('scan-measured-weight')), findsNothing);
      api.sessionUpdates.add(
        SessionUpdate(
          type: 'weight',
          revision: 3,
          weight: LiveWeightUpdate(
            state: 'ready',
            weight: LiveScaleWeight(
              calibratedGrams: 100,
              stabilityState: 'stable',
              tareStatus: 'tared',
              bootId: 'boot-fake',
              sequence: 1,
              hostReceivedAt: DateTime.utc(2026, 12, 13, 18, 0, 1),
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();
      expect(
        find.descendant(
          of: find.byKey(const ValueKey('scan-measured-weight')),
          matching: find.text('100 g'),
        ),
        findsOneWidget,
      );
      expect(find.byKey(const ValueKey('plate-food-apple')), findsOneWidget);
      expect(find.text('Energy'), findsOneWidget);
      expect(find.text('52 kcal'), findsOneWidget);
      expect(find.text('Protein'), findsOneWidget);
      expect(find.text('0.3 g'), findsOneWidget);
      await tester.ensureVisible(find.byKey(const ValueKey('nutrition-apple')));
      await tester.pumpAndSettle();
      await tester.tap(find.byKey(const ValueKey('nutrition-apple')));
      await tester.pumpAndSettle();
      expect(find.text('10.4 g'), findsWidgets);
      expect(find.textContaining('fixture:apple'), findsOneWidget);
      Navigator.pop(tester.element(find.textContaining('fixture:apple')));
      await tester.pumpAndSettle();

      final snapshot = _liveSession(revision: 4, netMassG: 150);
      api.activeSession = snapshot;
      api.sessionUpdates.add(
        SessionUpdate(type: 'snapshot', revision: 4, snapshot: snapshot),
      );
      api.sessionUpdates.add(
        SessionUpdate(
          type: 'weight',
          revision: 4,
          weight: LiveWeightUpdate(
            state: 'ready',
            weight: LiveScaleWeight(
              calibratedGrams: 150,
              stabilityState: 'stable',
              tareStatus: 'tared',
              bootId: 'boot-fake',
              sequence: 2,
              hostReceivedAt: DateTime.utc(2026, 12, 13, 18, 0, 2),
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();
      expect(
        find.descendant(
          of: find.byKey(const ValueKey('scan-measured-weight')),
          matching: find.text('150 g'),
        ),
        findsOneWidget,
      );

      final afterEvent = _liveSession(revision: 5, netMassG: 225);
      api.activeSession = afterEvent;
      api.sessionUpdates.add(
        const SessionUpdate(
          type: 'event',
          revision: 5,
          event: MealEvent(
            eventId: 'event-5',
            kind: 'food_added',
            status: 'confirmed',
            foodId: 'apple',
            deltaMassG: 75,
            revision: 5,
          ),
        ),
      );
      api.sessionUpdates.add(
        SessionUpdate(
          type: 'weight',
          revision: 5,
          weight: LiveWeightUpdate(
            state: 'ready',
            weight: LiveScaleWeight(
              calibratedGrams: 225,
              stabilityState: 'stable',
              tareStatus: 'tared',
              bootId: 'boot-fake',
              sequence: 3,
              hostReceivedAt: DateTime.utc(2026, 12, 13, 18, 0, 3),
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();
      expect(
        find.descendant(
          of: find.byKey(const ValueKey('scan-measured-weight')),
          matching: find.text('225 g'),
        ),
        findsOneWidget,
      );
      expect(find.byKey(const ValueKey('session-event-event-5')), findsNothing);
      final appleMass = find.byKey(
        const ValueKey('ingredient-mass-apple'),
        skipOffstage: false,
      );
      expect(appleMass, findsOneWidget);
      await tester.ensureVisible(appleMass);
      expect(find.text('225 g'), findsNWidgets(2));
      api.sessionUpdates.add(
        SessionUpdate(type: 'snapshot', revision: 4, snapshot: snapshot),
      );
      await tester.pumpAndSettle();
      expect(
        find.descendant(
          of: find.byKey(const ValueKey('scan-measured-weight')),
          matching: find.text('225 g'),
        ),
        findsOneWidget,
      );

      api.failNextSave = true;
      await _tapVisible(tester, const ValueKey('save-live-meal'));
      expect(api.lastSaveTimezoneName, 'America/New_York');
      expect(api.saveCount, 1);
      expect(find.text('Meal saved'), findsNothing);
      expect(find.byType(SnSaveCheck), findsNothing);
      final firstSaveKey = api.saveCommands.single.idempotencyKey;

      await _tapVisible(tester, const ValueKey('save-live-meal'));
      expect(api.saveCount, 2);
      expect(api.saveCommands.last.idempotencyKey, firstSaveKey);
      expect(find.text('Meal saved'), findsOneWidget);
      expect(find.byType(SnSaveCheck), findsOneWidget);
      expect(find.byKey(const ValueKey('save-live-meal')), findsNothing);

      await tester.pumpWidget(const SizedBox());
      await api.sessionUpdates.close();
    },
  );

  testWidgets('connected scan resolves an unresolved event idempotently', (
    tester,
  ) async {
    final api = _FakeApi()
      ..activeSession = _liveSession(
        revision: 8,
        netMassG: 100,
        status: 'review_required',
        unresolvedMassG: 20,
        attributedMassG: const {'apple_raw': 30},
      )
      ..sessionEvents = const [
        MealEvent(
          eventId: 'event-review',
          kind: 'mass_change',
          status: 'unresolved',
          foodId: null,
          deltaMassG: 20,
          revision: 8,
        ),
      ]
      ..failNextResolve = true;
    await tester.pumpWidget(
      SmartNutriApp(
        key: UniqueKey(),
        api: api,
        defaultApiEndpoint: 'https://smartnutri.test',
      ),
    );
    await _tapVisible(tester, const ValueKey('welcome-sign-in'));
    await tester.enterText(
      find.byKey(const ValueKey('account-email')),
      'owner@example.com',
    );
    await tester.enterText(
      find.byKey(const ValueKey('account-password')),
      'correct horse battery staple',
    );
    await _tapVisible(tester, const ValueKey('sign-in'));
    await _tapVisible(tester, const ValueKey('connected-scan-tab'));

    await _tapVisibleAndPump(
      tester,
      const ValueKey('review-event-event-review'),
    );
    await tester.pumpAndSettle();
    expect(find.text('Review measured change'), findsOneWidget);
    expect(find.textContaining('Measured +20 g'), findsOneWidget);
    final appleFood = find.byKey(const ValueKey('catalog-food-apple_raw'));
    await tester.ensureVisible(appleFood);
    await tester.tap(appleFood);
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const ValueKey('confirm-food-resolution')));
    await tester.pumpAndSettle();
    expect(api.resolveCommands, hasLength(1));
    expect(find.text('Retry assignment'), findsOneWidget);

    await _tapVisibleAndPump(
      tester,
      const ValueKey('review-event-event-review'),
    );
    expect(api.resolveCommands, hasLength(2));
    expect(
      api.resolveCommands.last.idempotencyKey,
      api.resolveCommands.first.idempotencyKey,
    );
    expect(api.resolveCommands.last.expectedRevision, 8);
    expect(api.resolveCommands.last.foodId, 'apple_raw');
    expect(api.activeSession?.status, 'ready');
    expect(api.activeSession?.unresolvedMassG, 0);
    expect(api.activeSession?.attributedMassG['apple_raw'], 50);
    expect(
      find.byKey(const ValueKey('review-event-event-review')),
      findsNothing,
    );

    await tester.pumpWidget(const SizedBox());
    await api.sessionUpdates.close();
  });

  testWidgets('review picker blocks removals beyond attributed food mass', (
    tester,
  ) async {
    final api = _FakeApi()
      ..activeSession = _liveSession(
        revision: 12,
        netMassG: 100,
        status: 'review_required',
        unresolvedMassG: -20,
        attributedMassG: const {'apple_raw': 10, 'banana_raw': 30},
      )
      ..sessionEvents = const [
        MealEvent(
          eventId: 'event-removal',
          kind: 'mass_change',
          status: 'unresolved',
          foodId: null,
          deltaMassG: -20,
          revision: 12,
        ),
      ]
      ..catalogItems = const [
        FoodCatalogItem(
          foodId: 'apple_raw',
          version: 'fdc-1',
          source: 'USDA_FDC',
          sourceRecordId: '123',
          energyKcalPer100G: 52,
        ),
        FoodCatalogItem(
          foodId: 'banana_raw',
          version: 'fdc-2',
          source: 'USDA_FDC',
          sourceRecordId: '456',
          energyKcalPer100G: 89,
        ),
      ];
    await tester.pumpWidget(
      SmartNutriApp(
        key: UniqueKey(),
        api: api,
        defaultApiEndpoint: 'https://smartnutri.test',
      ),
    );
    await _tapVisible(tester, const ValueKey('welcome-sign-in'));
    await tester.enterText(
      find.byKey(const ValueKey('account-email')),
      'owner@example.com',
    );
    await tester.enterText(
      find.byKey(const ValueKey('account-password')),
      'correct horse battery staple',
    );
    await _tapVisible(tester, const ValueKey('sign-in'));
    await _tapVisible(tester, const ValueKey('connected-scan-tab'));
    await _tapVisibleAndPump(
      tester,
      const ValueKey('review-event-event-removal'),
    );
    await tester.pumpAndSettle();

    expect(
      tester
          .widget<ListTile>(
            find.byKey(const ValueKey('catalog-food-apple_raw')),
          )
          .enabled,
      isFalse,
    );
    expect(
      tester
          .widget<ListTile>(
            find.byKey(const ValueKey('catalog-food-banana_raw')),
          )
          .enabled,
      isTrue,
    );
    final bananaFood = find.byKey(const ValueKey('catalog-food-banana_raw'));
    await tester.ensureVisible(bananaFood);
    await tester.tap(bananaFood);
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const ValueKey('confirm-food-resolution')));
    await tester.pumpAndSettle();
    expect(api.resolveCommands.single.foodId, 'banana_raw');
    expect(api.activeSession?.unresolvedMassG, 0);
    expect(api.activeSession?.attributedMassG['banana_raw'], 10);

    await tester.pumpWidget(const SizedBox());
    await api.sessionUpdates.close();
  });

  testWidgets('review stepper assigns a signed change across foods', (
    tester,
  ) async {
    final api = _FakeApi()
      ..activeSession = _liveSession(
        revision: 8,
        netMassG: 20,
        status: 'review_required',
        unresolvedMassG: 20,
        attributedMassG: const {},
      )
      ..sessionEvents = const [
        MealEvent(
          eventId: 'event-split',
          kind: 'mass_change',
          status: 'unresolved',
          foodId: null,
          deltaMassG: 20,
          revision: 8,
        ),
      ]
      ..catalogItems = const [
        FoodCatalogItem(
          foodId: 'apple_raw',
          version: 'fdc-1',
          source: 'USDA_FDC',
          sourceRecordId: 'apple-record',
          preparation: 'raw',
          energyKcalPer100G: 52,
        ),
        FoodCatalogItem(
          foodId: 'banana_raw',
          version: 'fdc-2',
          source: 'USDA_FDC',
          sourceRecordId: 'banana-record',
          preparation: 'raw',
          energyKcalPer100G: 89,
        ),
      ];
    await tester.pumpWidget(
      SmartNutriApp(
        key: UniqueKey(),
        api: api,
        defaultApiEndpoint: 'https://smartnutri.test',
      ),
    );
    await _tapVisible(tester, const ValueKey('welcome-sign-in'));
    await tester.enterText(
      find.byKey(const ValueKey('account-email')),
      'owner@example.com',
    );
    await tester.enterText(
      find.byKey(const ValueKey('account-password')),
      'correct horse battery staple',
    );
    await _tapVisible(tester, const ValueKey('sign-in'));
    await _tapVisible(tester, const ValueKey('connected-scan-tab'));

    await _tapVisibleAndPump(
      tester,
      const ValueKey('review-event-event-split'),
    );
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const ValueKey('review-mass-decrease')));
    await tester.pump();
    expect(find.textContaining('1 g unassigned'), findsOneWidget);
    final appleFood = find.byKey(const ValueKey('catalog-food-apple_raw'));
    await tester.ensureVisible(appleFood);
    await tester.tap(appleFood);
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const ValueKey('confirm-food-resolution')));
    await tester.pumpAndSettle();
    expect(api.resolveCommands.single.assignedMassG, 19);
    expect(api.activeSession!.status, 'review_required');
    expect(api.activeSession!.unresolvedMassG, 1);
    expect(api.activeSession!.attributedMassG['apple_raw'], 19);

    await _tapVisibleAndPump(
      tester,
      const ValueKey('review-event-event-split'),
    );
    await tester.pumpAndSettle();
    final bananaFood = find.byKey(const ValueKey('catalog-food-banana_raw'));
    await tester.ensureVisible(bananaFood);
    await tester.tap(bananaFood);
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const ValueKey('confirm-food-resolution')));
    await tester.pumpAndSettle();
    expect(api.resolveCommands, hasLength(2));
    expect(api.resolveCommands.last.assignedMassG, 1);
    expect(api.resolveCommands.last.expectedRevision, 9);
    expect(api.activeSession!.status, 'ready');
    expect(api.activeSession!.unresolvedMassG, 0);
    expect(api.activeSession!.attributedMassG, {
      'apple_raw': 19,
      'banana_raw': 1,
    });

    await tester.pumpWidget(const SizedBox());
    await api.sessionUpdates.close();
  });

  testWidgets('live review accepts distinct events at the same revision', (
    tester,
  ) async {
    final api = _FakeApi()
      ..activeSession = _liveSession(
        revision: 8,
        netMassG: 20,
        status: 'review_required',
        unresolvedMassG: 4,
        attributedMassG: const {'apple_raw': 16},
      );
    await tester.pumpWidget(
      SmartNutriApp(
        key: UniqueKey(),
        api: api,
        defaultApiEndpoint: 'https://smartnutri.test',
      ),
    );
    await _tapVisible(tester, const ValueKey('welcome-sign-in'));
    await tester.enterText(
      find.byKey(const ValueKey('account-email')),
      'owner@example.com',
    );
    await tester.enterText(
      find.byKey(const ValueKey('account-password')),
      'correct horse battery staple',
    );
    await _tapVisible(tester, const ValueKey('sign-in'));
    await _tapVisible(tester, const ValueKey('connected-scan-tab'));

    api.sessionUpdates.add(
      const SessionUpdate(
        type: 'event',
        revision: 9,
        event: MealEvent(
          eventId: 'resolution-event',
          kind: 'resolution',
          status: 'committed',
          foodId: 'apple_raw',
          deltaMassG: 1,
          revision: 9,
        ),
      ),
    );
    api.sessionUpdates.add(
      const SessionUpdate(
        type: 'event',
        revision: 9,
        event: MealEvent(
          eventId: 'unresolved-event',
          kind: 'mass_change',
          status: 'unresolved',
          foodId: null,
          deltaMassG: 3,
          revision: 9,
        ),
      ),
    );
    await tester.pumpAndSettle();
    expect(
      find.byKey(const ValueKey('review-event-unresolved-event')),
      findsOneWidget,
    );
    expect(find.textContaining('Add 3 g'), findsOneWidget);

    await tester.pumpWidget(const SizedBox());
    await api.sessionUpdates.close();
  });

  testWidgets('normal welcome hides the developer fixture preview', (
    tester,
  ) async {
    await tester.pumpWidget(SmartNutriApp(key: UniqueKey()));
    expect(find.text('Your plate, understood.'), findsOneWidget);
    expect(find.byKey(const ValueKey('open-fixture-preview')), findsNothing);
    expect(find.text('ISOLATED SANDBOX'), findsNothing);
    expect(find.text('NO HARDWARE'), findsNothing);
  });

  testWidgets('preview empty states keep connection messaging concise', (
    tester,
  ) async {
    await tester.pumpWidget(
      SmartNutriApp(key: UniqueKey(), enableDeveloperFixturePreview: true),
    );
    expect(find.text('Your plate, understood.'), findsOneWidget);
    await _tapVisible(tester, const ValueKey('open-fixture-preview'));
    expect(find.text('LOCAL PREVIEW'), findsOneWidget);
    expect(find.text('No meals yet'), findsOneWidget);
    expect(find.text('NOT CONNECTED'), findsNothing);
    expect(find.text('No live device data.'), findsNothing);

    await _tapVisible(tester, const ValueKey('diary-tab'));
    expect(find.text('No saved meals'), findsOneWidget);
    expect(find.text('Fixture meals stay in this demo.'), findsNothing);

    await _tapVisible(tester, const ValueKey('profile-tab'));
    expect(find.text('Connections'), findsOneWidget);
    expect(find.text('Local app preview'), findsNothing);

    await _tapVisible(tester, const ValueKey('scan-tab'));
    expect(find.text('Scan unavailable'), findsOneWidget);
    expect(find.text('Connect service, camera and scale.'), findsOneWidget);
  });

  testWidgets(
    'manual fixture flow saves an isolated diary entry without inventing nutrition',
    (tester) async {
      await tester.pumpWidget(
        SmartNutriApp(key: UniqueKey(), enableDeveloperFixturePreview: true),
      );
      await _tapVisible(tester, const ValueKey('open-fixture-preview'));
      await _tapVisible(tester, const ValueKey('scan-tab'));
      await _tapVisible(tester, const ValueKey('fixture-preview'));
      expect(
        find.text('DEMO MODE · manual fixture values only'),
        findsOneWidget,
      );

      await _tapVisible(tester, const ValueKey('begin-fixture-flow'));
      await _tapVisible(tester, const ValueKey('fixture-tare'));
      await tester.enterText(
        find.byKey(const ValueKey('fixture-grams')),
        '135',
      );
      await _tapVisible(tester, const ValueKey('add-fixture-event'));
      expect(find.text('135 g'), findsOneWidget);

      await _tapVisible(tester, const ValueKey('review-fixture-meal'));
      expect(
        find.text('Nutrition is not calculated in this demo.'),
        findsOneWidget,
      );
      await _tapVisible(tester, const ValueKey('save-fixture-meal'));
      expect(find.text('Fixture meal saved'), findsOneWidget);
      expect(find.byType(SnSaveCheck), findsNothing);

      await _tapVisible(tester, const ValueKey('diary-tab'));
      expect(find.text('LOCAL PREVIEW'), findsOneWidget);
      expect(find.text('Fixture meal 1'), findsOneWidget);
      expect(find.text('135 g'), findsOneWidget);
      expect(find.text('Nutrition was not calculated.'), findsOneWidget);
    },
  );

  testWidgets('fixture data can be reset and device states stay explicit', (
    tester,
  ) async {
    await tester.pumpWidget(
      SmartNutriApp(key: UniqueKey(), enableDeveloperFixturePreview: true),
    );
    await _tapVisible(tester, const ValueKey('open-fixture-preview'));
    await _tapVisible(tester, const ValueKey('profile-tab'));
    expect(find.text('Not connected'), findsOneWidget);
    expect(find.text('Not configured'), findsNWidgets(2));

    await _tapVisible(tester, const ValueKey('scan-tab'));
    await _tapVisible(tester, const ValueKey('fixture-preview'));
    await _tapVisible(tester, const ValueKey('profile-tab'));
    await _tapVisible(tester, const ValueKey('reset-fixture-data'));
    expect(find.text('LOCAL PREVIEW'), findsOneWidget);
    expect(find.text('No meals yet'), findsOneWidget);
  });

  testWidgets('account screens read actual API state and sign out', (
    tester,
  ) async {
    final api = _FakeApi();
    await tester.pumpWidget(
      SmartNutriApp(
        key: UniqueKey(),
        api: api,
        defaultApiEndpoint: 'https://smartnutri.test',
      ),
    );
    await _tapVisible(tester, const ValueKey('welcome-sign-in'));
    await tester.enterText(
      find.byKey(const ValueKey('account-email')),
      'owner@example.com',
    );
    await tester.enterText(
      find.byKey(const ValueKey('account-password')),
      'correct horse battery staple',
    );
    await _tapVisible(tester, const ValueKey('sign-in'));
    expect(find.text('Signed in to the local service.'), findsNothing);
    expect(
      find.byKey(const ValueKey('connected-today-heading')),
      findsOneWidget,
    );
    expect(find.text('40 kcal'), findsNothing);
    expect(
      find.text('A complete energy total is unavailable.'),
      findsOneWidget,
    );

    await _tapVisible(tester, const ValueKey('connected-today-open-scan'));
    expect(find.text('Scale offline'), findsOneWidget);
    expect(find.text('Pair scale'), findsOneWidget);
    expect(find.byKey(const ValueKey('fixture-start-session')), findsNothing);
    await tester.tap(find.byKey(const ValueKey('connected-today-tab')));
    await tester.pumpAndSettle();
    final todayHeading = find.byKey(
      const ValueKey('connected-today-heading'),
      skipOffstage: false,
    );
    expect(todayHeading, findsOneWidget);
    await tester.ensureVisible(todayHeading);
    await tester.pumpAndSettle();
    final trendsButton = find.byKey(
      const ValueKey('connected-today-open-trends'),
    );
    expect(trendsButton, findsOneWidget);
    await tester.tap(trendsButton);
    await tester.pumpAndSettle();
    expect(find.text('This week'), findsOneWidget);
    expect(find.text('No saved meals this week'), findsOneWidget);
    expect(api.dailyRequests, hasLength(7));
    expect(
      api.dailyRequests.every((request) => request.$2 == 'Africa/Cairo'),
      isTrue,
    );
    expect(find.text('0 kcal'), findsNothing);
    await tester.pageBack();
    await tester.pumpAndSettle();

    await _tapVisible(tester, const ValueKey('connected-diary-tab'));
    expect(find.text('Diary').first, findsOneWidget);
    expect(find.text('100 g meal'), findsOneWidget);
    await _tapVisible(tester, const ValueKey('meal-detail-meal-1'));
    expect(find.text('Saved meal'), findsOneWidget);
    expect(find.byKey(const ValueKey('meal-measured-mass')), findsOneWidget);
    await tester.scrollUntilVisible(
      find.text('Attributed 100 g'),
      180,
      scrollable: find.byType(Scrollable).first,
    );
    expect(find.text('Attributed 100 g'), findsOneWidget);
    expect(find.text('Nutrition estimate incomplete'), findsOneWidget);
    expect(find.textContaining('40 kcal'), findsNothing);
    await tester.pageBack();
    await tester.pumpAndSettle();

    await _tapVisible(tester, const ValueKey('connected-profile-tab'));
    expect(find.text('Test Owner'), findsOneWidget);
    expect(find.text('owner@example.com'), findsOneWidget);
    expect(find.byType(SnProfileSystemArt), findsOneWidget);
    for (final entry in const [
      ('goal-energy', '2000'),
      ('goal-protein', '80'),
      ('goal-carbohydrate', '250'),
      ('goal-fat', '70'),
    ]) {
      final field = find.byKey(ValueKey(entry.$1));
      await tester.scrollUntilVisible(
        field,
        180,
        scrollable: find.byType(Scrollable).first,
      );
      await tester.enterText(field, entry.$2);
    }
    await _tapVisible(tester, const ValueKey('save-goals'));
    expect(api.goalUpdates, hasLength(1));
    expect(api.goalUpdates.single.energyKcal, 2000);
    expect(api.goalUpdates.single.proteinG, 80);
    expect(api.goalUpdates.single.carbohydrateG, 250);
    expect(api.goalUpdates.single.fatG, 70);
    await _tapVisible(tester, const ValueKey('connected-logout'));
    await tester.pumpAndSettle();
    expect(find.text('Your plate, understood.'), findsOneWidget);
    expect(api.loggedOut, isTrue);
  });

  testWidgets(
    'fixture scan starts, tares and submits repeated plus distinct sourced foods',
    (tester) async {
      final api = _FakeApi()..mode = 'fixture';
      await tester.pumpWidget(
        SmartNutriApp(
          key: UniqueKey(),
          api: api,
          defaultApiEndpoint: 'https://smartnutri.test',
        ),
      );
      await _tapVisible(tester, const ValueKey('welcome-sign-in'));
      await tester.enterText(
        find.byKey(const ValueKey('account-email')),
        'owner@example.com',
      );
      await tester.enterText(
        find.byKey(const ValueKey('account-password')),
        'correct horse battery staple',
      );
      await _tapVisible(tester, const ValueKey('sign-in'));
      await _tapVisible(tester, const ValueKey('connected-today-open-scan'));

      expect(find.text('FIXTURE MODE'), findsOneWidget);
      expect(find.text('No hardware is contacted.'), findsOneWidget);
      await _tapVisible(tester, const ValueKey('fixture-start-session'));
      expect(api.registeredDeviceIds, ['fixture-scale']);
      expect(api.sessionStartCommands, hasLength(1));
      expect(api.sessionStartCommands.single.taxonomyVersion, 'fdc-1');
      await _tapVisible(tester, const ValueKey('fixture-tare'));
      expect(api.tareCommands.single.emptyPlateVerified, isTrue);
      expect(api.tareCommands.single.weight.calibratedGrams, 0);
      expect(find.text('Test foods'), findsOneWidget);

      await _tapVisible(tester, const ValueKey('fixture-add-apple-100g'));
      await _tapVisible(tester, const ValueKey('fixture-add-apple-50g'));
      await _tapVisible(tester, const ValueKey('fixture-add-strawberry-80g'));

      expect(api.fixtureObservationCommands, hasLength(3));
      expect(
        api.fixtureObservationCommands
            .map((command) => command.afterWeight.calibratedGrams)
            .toList(),
        [100, 150, 230],
      );
      expect(
        api.fixtureObservationCommands
            .map(
              (command) => command.afterFrames.first.detections.single.foodId,
            )
            .toList(),
        ['apple_raw', 'apple_raw', 'strawberry_raw'],
      );
      expect(
        api.fixtureObservationCommands.every(
          (command) =>
              command.beforeFrames.every((frame) => frame.detections.isEmpty),
        ),
        isTrue,
      );
      expect(api.activeSession!.netMassG, 230);
      expect(api.activeSession!.attributedMassG, {
        'apple_raw': 150,
        'strawberry_raw': 80,
      });
    },
  );

  testWidgets(
    'meal corrections preserve measured mass and retry idempotently',
    (tester) async {
      final api = _FakeApi()
        ..diaryMeal = _savedMeal(
          netMassG: 100,
          ingredientMasses: const {'apple': 60, 'banana': 40},
        )
        ..failNextEdit = true;
      await tester.pumpWidget(
        SmartNutriApp(
          key: UniqueKey(),
          api: api,
          defaultApiEndpoint: 'https://smartnutri.test',
        ),
      );
      await _tapVisible(tester, const ValueKey('welcome-sign-in'));
      await tester.enterText(
        find.byKey(const ValueKey('account-email')),
        'owner@example.com',
      );
      await tester.enterText(
        find.byKey(const ValueKey('account-password')),
        'correct horse battery staple',
      );
      await _tapVisible(tester, const ValueKey('sign-in'));
      await _tapVisible(tester, const ValueKey('connected-diary-tab'));
      await _tapVisible(tester, const ValueKey('meal-detail-meal-1'));
      await _tapVisible(tester, const ValueKey('meal-detail-edit'));

      final appleAmount = find.byKey(const ValueKey('meal-edit-amount-apple'));
      await tester.scrollUntilVisible(
        appleAmount,
        180,
        scrollable: find.byType(Scrollable).first,
      );
      await tester.enterText(appleAmount, '55');
      final bananaAmount = find.byKey(
        const ValueKey('meal-edit-amount-banana'),
      );
      await tester.scrollUntilVisible(
        bananaAmount,
        180,
        scrollable: find.byType(Scrollable).first,
      );
      await tester.enterText(bananaAmount, '50');
      expect(
        tester
            .widget<FilledButton>(find.byKey(const ValueKey('meal-edit-save')))
            .onPressed,
        isNotNull,
      );

      await tester.tap(find.byKey(const ValueKey('meal-edit-save')));
      await tester.pumpAndSettle();
      expect(api.editCommands, isEmpty);
      await tester.enterText(bananaAmount, '45');
      await tester.tap(find.byKey(const ValueKey('meal-edit-save')));
      await tester.pumpAndSettle();
      expect(api.editCommands, hasLength(1));
      final editError = find.text(
        'The local service could not update this meal.',
      );
      await tester.scrollUntilVisible(
        editError,
        -180,
        scrollable: find.byType(Scrollable).first,
      );
      expect(editError, findsOneWidget);
      expect(api.editCommands.single.ingredientsG, {'apple': 55, 'banana': 45});
      final firstIdempotencyKey = api.editCommands.single.idempotencyKey;

      await tester.tap(find.byKey(const ValueKey('meal-edit-save')));
      await tester.pumpAndSettle();
      expect(api.editCommands, hasLength(2));
      expect(api.editCommands.last.idempotencyKey, firstIdempotencyKey);
      expect(find.text('Meal changes saved'), findsOneWidget);
      expect(
        find.text('The local service could not update this meal.'),
        findsNothing,
      );
      expect(api.diaryMeal!.revision, 3);
      await tester.scrollUntilVisible(
        find.text('Attributed 55 g'),
        -180,
        scrollable: find.byType(Scrollable).first,
      );
      expect(find.text('Attributed 55 g'), findsOneWidget);
    },
  );

  testWidgets('saved meal portion stepper preserves the measured total', (
    tester,
  ) async {
    final api = _FakeApi()
      ..diaryMeal = _savedMeal(
        netMassG: 100,
        ingredientMasses: const {'apple': 60, 'banana': 40},
      );
    await tester.pumpWidget(
      SmartNutriApp(
        key: UniqueKey(),
        api: api,
        defaultApiEndpoint: 'https://smartnutri.test',
      ),
    );
    await _tapVisible(tester, const ValueKey('welcome-sign-in'));
    await tester.enterText(
      find.byKey(const ValueKey('account-email')),
      'owner@example.com',
    );
    await tester.enterText(
      find.byKey(const ValueKey('account-password')),
      'correct horse battery staple',
    );
    await _tapVisible(tester, const ValueKey('sign-in'));
    await _tapVisible(tester, const ValueKey('connected-diary-tab'));
    await _tapVisible(tester, const ValueKey('meal-detail-meal-1'));
    await _tapVisible(tester, const ValueKey('meal-detail-edit'));

    final decreaseApple = find.byKey(
      const ValueKey('meal-edit-decrease-apple'),
    );
    await tester.scrollUntilVisible(
      decreaseApple,
      180,
      scrollable: find.byType(Scrollable).first,
    );
    await tester.tap(decreaseApple);
    await tester.pump();

    final increaseBanana = find.byKey(
      const ValueKey('meal-edit-increase-banana'),
    );
    await tester.scrollUntilVisible(
      increaseBanana,
      180,
      scrollable: find.byType(Scrollable).first,
    );
    await tester.tap(increaseBanana);
    await tester.pump();

    expect(
      find.text('Attributed 100 g + unassigned 0 g = measured 100 g.'),
      findsOneWidget,
    );
    await tester.tap(find.byKey(const ValueKey('meal-edit-save')));
    await tester.pumpAndSettle();
    expect(api.editCommands, hasLength(1));
    expect(api.editCommands.single.ingredientsG, {'apple': 59, 'banana': 41});
    expect(api.diaryMeal!.unresolvedMassG, 0);
  });

  testWidgets(
    'deleting a saved meal requires confirmation and refreshes diary',
    (tester) async {
      final api = _FakeApi();
      await tester.pumpWidget(
        SmartNutriApp(
          key: UniqueKey(),
          api: api,
          defaultApiEndpoint: 'https://smartnutri.test',
        ),
      );
      await _tapVisible(tester, const ValueKey('welcome-sign-in'));
      await tester.enterText(
        find.byKey(const ValueKey('account-email')),
        'owner@example.com',
      );
      await tester.enterText(
        find.byKey(const ValueKey('account-password')),
        'correct horse battery staple',
      );
      await _tapVisible(tester, const ValueKey('sign-in'));
      await _tapVisible(tester, const ValueKey('connected-diary-tab'));
      await _tapVisible(tester, const ValueKey('meal-detail-meal-1'));
      await tester.tap(find.byKey(const ValueKey('meal-detail-delete')));
      await tester.pumpAndSettle();
      expect(find.text('Delete this meal?'), findsOneWidget);
      expect(api.deleteCommands, isEmpty);
      await tester.tap(find.byKey(const ValueKey('meal-delete-cancel')));
      await tester.pumpAndSettle();
      expect(find.text('Saved meal'), findsOneWidget);
      expect(api.deleteCommands, isEmpty);

      await tester.tap(find.byKey(const ValueKey('meal-detail-delete')));
      await tester.pumpAndSettle();
      await tester.tap(find.byKey(const ValueKey('meal-delete-confirm')));
      await tester.pumpAndSettle();
      expect(api.deleteCommands, hasLength(1));
      expect(api.deleteCommands.single.expectedRevision, 2);
      expect(api.diaryMeal!.isDeleted, isTrue);
      expect(find.text('No saved meals yet'), findsOneWidget);
    },
  );
}

class _FakeApi extends Fake implements SmartNutriApi {
  String? _endpoint;
  String mode = 'production';
  bool loggedOut = false;
  int registrationCount = 0;
  String? registeredDisplayName;
  String timezoneName = 'Africa/Cairo';
  bool failNextSave = false;
  bool failNextResolve = false;
  bool failNextEdit = false;
  bool failNextDelete = false;
  SavedMeal? diaryMeal;
  MealSessionSnapshot? activeSession;
  List<MealEvent> sessionEvents = const [];
  int saveCount = 0;
  final List<MealEditCommand> editCommands = [];
  final List<MealDeleteCommand> deleteCommands = [];
  final List<GoalUpdate> goalUpdates = [];
  final List<(DateTime?, String?)> dailyRequests = [];
  String? lastSaveTimezoneName;
  final List<MealSaveCommand> saveCommands = [];
  final List<EventResolutionCommand> resolveCommands = [];
  final List<String> registeredDeviceIds = [];
  final List<SessionStartCommand> sessionStartCommands = [];
  final List<TareCommand> tareCommands = [];
  final List<MealObservationCommand> fixtureObservationCommands = [];
  List<FoodCatalogItem> catalogItems = const [
    FoodCatalogItem(
      foodId: 'apple_raw',
      version: 'fdc-1',
      source: 'USDA_FDC',
      sourceRecordId: '123',
      energyKcalPer100G: 52,
    ),
  ];
  final StreamController<SessionUpdate> sessionUpdates =
      StreamController<SessionUpdate>.broadcast();

  @override
  String? get endpoint => _endpoint;

  @override
  Future<void> configureEndpoint(String endpoint) async {
    _endpoint = endpoint;
  }

  @override
  Future<ApiUser?> restoreSession() async => null;

  @override
  Future<RegistrationResult> register(
    String email,
    String password, {
    String? displayName,
  }) async {
    registrationCount++;
    registeredDisplayName = displayName;
    return const RegistrationResult(
      message: 'If registration can be completed, sign in to continue.',
    );
  }

  @override
  Future<ApiUser> login(String email, String password) async =>
      ApiUser(userId: 'user-1', email: email, displayName: 'Test Owner');

  @override
  Future<void> logout() async {
    loggedOut = true;
  }

  @override
  Future<ApiUser> me() async => const ApiUser(
    userId: 'user-1',
    email: 'owner@example.com',
    displayName: 'Test Owner',
  );

  @override
  Future<ServiceHealth> health() async => ServiceHealth(
    api: 'available',
    mode: mode,
    camera: 'not_configured',
    scale: 'not_configured',
    detector: mode == 'fixture' ? 'not_configured' : 'model_not_ready',
  );

  @override
  Future<GoalSettings> goals() async =>
      GoalSettings(configured: false, timezoneName: timezoneName);

  @override
  Future<GoalSettings> updateGoals(GoalUpdate values) async {
    goalUpdates.add(values);
    return GoalSettings(
      configured: true,
      timezoneName: values.timezoneName,
      energyKcal: values.energyKcal,
      proteinG: values.proteinG,
      carbohydrateG: values.carbohydrateG,
      fatG: values.fatG,
      fiberG: values.fiberG,
      sodiumMg: values.sodiumMg,
    );
  }

  @override
  Future<DailySummary> dailySummary({
    DateTime? localDay,
    String? timezone,
  }) async {
    if (localDay != null) {
      dailyRequests.add((localDay, timezone));
      return DailySummary(
        localDay:
            '${localDay.year.toString().padLeft(4, '0')}-'
            '${localDay.month.toString().padLeft(2, '0')}-'
            '${localDay.day.toString().padLeft(2, '0')}',
        timezoneName: timezone ?? timezoneName,
        mealCount: 0,
        netMassG: 0,
        nutrientTotals: const {},
        nutrientCoverageG: const {},
        nutritionComplete: true,
      );
    }
    return const DailySummary(
      localDay: '2026-12-09',
      timezoneName: 'Africa/Cairo',
      mealCount: 1,
      netMassG: 100,
      nutrientTotals: {'energy_kcal': 40},
      nutrientCoverageG: {},
      nutritionComplete: false,
    );
  }

  @override
  Future<List<DeviceState>> devices() async => const [];

  @override
  Future<void> registerDevice(String deviceId) async {
    registeredDeviceIds.add(deviceId);
  }

  @override
  Future<List<FoodCatalogItem>> catalog({
    String query = '',
    int limit = 50,
  }) async => catalogItems
      .where((food) => food.foodId.toLowerCase().contains(query.toLowerCase()))
      .take(limit)
      .toList();

  @override
  Future<MealSessionSnapshot?> currentSession() async => activeSession;

  @override
  Future<List<SavedMeal>> history({int limit = 50, int offset = 0}) async {
    final meal = diaryMeal ?? _savedMeal();
    return meal.isDeleted ? [] : [meal];
  }

  @override
  Future<SavedMeal> meal(String mealId) async =>
      diaryMeal ?? _savedMeal(mealId: mealId);

  @override
  Future<List<MealEvent>> events(
    String sessionId, {
    int afterRevision = 0,
  }) async =>
      sessionEvents.where((event) => event.revision > afterRevision).toList();

  @override
  Future<MealSessionSnapshot> startSession(SessionStartCommand values) async {
    sessionStartCommands.add(values);
    activeSession = MealSessionSnapshot(
      sessionId: values.sessionId,
      userId: 'user-1',
      deviceId: values.deviceId,
      status: 'awaiting_tare',
      revision: 1,
      tareAcknowledged: false,
      netMassG: 0,
      unresolvedMassG: 0,
      attributedMassG: const {},
    );
    return activeSession!;
  }

  @override
  Future<MealSessionSnapshot> acknowledgeTare(
    String sessionId,
    TareCommand values,
  ) async {
    tareCommands.add(values);
    final current = activeSession!;
    activeSession = MealSessionSnapshot(
      sessionId: sessionId,
      userId: current.userId,
      deviceId: current.deviceId,
      status: 'ready',
      revision: current.revision + 1,
      tareAcknowledged: true,
      netMassG: 0,
      unresolvedMassG: 0,
      attributedMassG: const {},
      latestWeightSequence: values.weight.sequence,
    );
    return activeSession!;
  }

  @override
  Future<MealSessionSnapshot> submitObservation(
    String sessionId,
    MealObservationCommand values,
  ) async {
    fixtureObservationCommands.add(values);
    final current = activeSession!;
    final before = values.beforeWeight.calibratedGrams ?? current.netMassG;
    final after = values.afterWeight.calibratedGrams ?? before;
    final detections = values.afterFrames
        .expand((frame) => frame.detections)
        .toList(growable: false);
    final changedFood = detections.isEmpty ? null : detections.first.foodId;
    final attributed = Map<String, double>.from(current.attributedMassG);
    if (changedFood != null) {
      attributed.update(
        changedFood,
        (mass) => mass + after - before,
        ifAbsent: () => after - before,
      );
    }
    activeSession = MealSessionSnapshot(
      sessionId: sessionId,
      userId: current.userId,
      deviceId: current.deviceId,
      status: changedFood == null ? 'review_required' : 'ready',
      revision: current.revision + 1,
      tareAcknowledged: true,
      netMassG: after,
      unresolvedMassG: changedFood == null
          ? current.unresolvedMassG + after - before
          : current.unresolvedMassG,
      attributedMassG: attributed,
      latestWeightSequence: values.afterWeight.sequence,
    );
    return activeSession!;
  }

  @override
  Future<MealSessionSnapshot> resolveEvent(
    String sessionId,
    String eventId,
    EventResolutionCommand values,
  ) async {
    resolveCommands.add(values);
    if (failNextResolve) {
      failNextResolve = false;
      throw const ApiClientException(
        503,
        'service_unavailable',
        'The local service could not resolve this event.',
      );
    }
    final session = activeSession!;
    final event = sessionEvents.singleWhere((item) => item.eventId == eventId);
    final assignedMassG = values.assignedMassG ?? event.deltaMassG;
    final remainingMassG = event.deltaMassG - assignedMassG;
    final updatedUnresolvedMassG = session.unresolvedMassG - assignedMassG;
    final attributed = Map<String, double>.from(session.attributedMassG);
    attributed.update(
      values.foodId,
      (mass) => mass + assignedMassG,
      ifAbsent: () => assignedMassG,
    );
    attributed.removeWhere((_, mass) => mass.abs() < 0.0005);
    activeSession = MealSessionSnapshot(
      sessionId: session.sessionId,
      userId: session.userId,
      deviceId: session.deviceId,
      status:
          remainingMassG.abs() < 0.0005 && updatedUnresolvedMassG.abs() < 0.0005
          ? 'ready'
          : 'review_required',
      revision: session.revision + 1,
      tareAcknowledged: session.tareAcknowledged,
      netMassG: session.netMassG,
      unresolvedMassG: updatedUnresolvedMassG,
      ingredients: session.ingredients,
      nutrientTotals: session.nutrientTotals,
      nutrientCoverageG: session.nutrientCoverageG,
      nutritionComplete: session.nutritionComplete,
      attributedMassG: attributed,
    );
    sessionEvents = [
      for (final item in sessionEvents)
        if (item.eventId == eventId)
          MealEvent(
            eventId: item.eventId,
            kind: item.kind,
            status: remainingMassG.abs() < 0.0005 ? 'committed' : 'unresolved',
            foodId: remainingMassG.abs() < 0.0005 ? values.foodId : null,
            deltaMassG: remainingMassG,
            revision: activeSession!.revision,
          )
        else
          item,
      MealEvent(
        eventId: values.resolutionId,
        kind: 'resolution',
        status: 'committed',
        foodId: values.foodId,
        deltaMassG: assignedMassG,
        revision: activeSession!.revision,
      ),
    ];
    return activeSession!;
  }

  @override
  Future<SavedMeal> saveMeal(String sessionId, MealSaveCommand values) async {
    saveCount++;
    lastSaveTimezoneName = values.timezoneName;
    saveCommands.add(values);
    if (failNextSave) {
      failNextSave = false;
      throw const ApiClientException(
        503,
        'service_unavailable',
        'The local service could not save this meal.',
      );
    }
    return _savedMeal();
  }

  @override
  Future<SavedMeal> editMeal(String mealId, MealEditCommand values) async {
    editCommands.add(values);
    if (failNextEdit) {
      failNextEdit = false;
      throw const ApiClientException(
        503,
        'service_unavailable',
        'The local service could not update this meal.',
      );
    }
    final previous = diaryMeal ?? _savedMeal(mealId: mealId);
    final total = values.ingredientsG.values.fold<double>(
      0,
      (sum, grams) => sum + grams,
    );
    diaryMeal = _savedMeal(
      mealId: previous.mealId,
      revision: previous.revision + 1,
      netMassG: previous.netMassG,
      unresolvedMassG: previous.netMassG - total,
      ingredientMasses: values.ingredientsG,
    );
    return diaryMeal!;
  }

  @override
  Future<SavedMeal> deleteMeal(String mealId, MealDeleteCommand values) async {
    deleteCommands.add(values);
    if (failNextDelete) {
      failNextDelete = false;
      throw const ApiClientException(
        503,
        'service_unavailable',
        'The local service could not delete this meal.',
      );
    }
    final previous = diaryMeal ?? _savedMeal(mealId: mealId);
    diaryMeal = _savedMeal(
      mealId: previous.mealId,
      revision: previous.revision + 1,
      netMassG: previous.netMassG,
      unresolvedMassG: previous.unresolvedMassG,
      ingredientMasses: {
        for (final ingredient in previous.ingredients.values)
          ingredient.foodId: ingredient.massG,
      },
      isDeleted: true,
    );
    return diaryMeal!;
  }

  @override
  Stream<SessionUpdate> watchSession(
    String sessionId, {
    int maximumReconnects = 5,
  }) => sessionUpdates.stream;
}

MealSessionSnapshot _liveSession({
  required int revision,
  required double netMassG,
  String status = 'ready',
  double unresolvedMassG = 0,
  Map<String, double>? attributedMassG,
  Map<String, MealIngredient> ingredients = const {},
  Map<String, double?> nutrientTotals = const {},
  Map<String, double> nutrientCoverageG = const {},
  bool nutritionComplete = false,
}) => MealSessionSnapshot(
  sessionId: 'session-live',
  userId: 'user-1',
  deviceId: 'scale-1',
  status: status,
  revision: revision,
  tareAcknowledged: status != 'awaiting_tare',
  netMassG: netMassG,
  unresolvedMassG: unresolvedMassG,
  attributedMassG: attributedMassG ?? {'apple': netMassG},
  ingredients: ingredients,
  nutrientTotals: nutrientTotals,
  nutrientCoverageG: nutrientCoverageG,
  nutritionComplete: nutritionComplete,
);

SavedMeal _savedMeal({
  String mealId = 'meal-1',
  int revision = 2,
  double netMassG = 100,
  double unresolvedMassG = 0,
  Map<String, double> ingredientMasses = const {'apple': 100},
  bool isDeleted = false,
}) => SavedMeal(
  mealId: mealId,
  sessionId: 'session-1',
  revision: revision,
  savedAt: DateTime.utc(2026, 12, 9),
  timezoneName: 'Africa/Cairo',
  netMassG: netMassG,
  unresolvedMassG: unresolvedMassG,
  nutritionComplete: false,
  ingredients: {
    for (final entry in ingredientMasses.entries)
      entry.key: MealIngredient(
        foodId: entry.key,
        massG: entry.value,
        nutritionVersion: 'v1',
        source: null,
        sourceRecordId: null,
        nutrientsPer100G: const {},
        nutrientsTotal: const {},
      ),
  },
  nutrientTotals: const {'energy_kcal': 40},
  nutrientCoverageG: const {'energy_kcal': 100},
  isDeleted: isDeleted,
);

class _WidgetMemoryVault implements SecureTokenVault {
  StoredCredential? value;
  bool lanDemoEnabled = false;

  @override
  Future<StoredCredential?> read() async => value;

  @override
  Future<void> write(StoredCredential credential) async {
    value = credential;
  }

  @override
  Future<void> clear() async {
    value = null;
  }

  @override
  Future<bool> readLanDemoHttpEnabled() async => lanDemoEnabled;

  @override
  Future<void> writeLanDemoHttpEnabled(bool enabled) async {
    lanDemoEnabled = enabled;
  }
}
