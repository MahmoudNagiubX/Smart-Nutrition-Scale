import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:smartnutri_app/src/smartnutri_app.dart';
import 'package:smartnutri_app/src/api_client.dart';
import 'package:smartnutri_app/src/api_models.dart';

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

void main() {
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
    expect(
      find.image(const AssetImage('assets/scale/scale_model_preview.png')),
      findsOneWidget,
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
        'Connected to the local service. API: available; camera: not_configured; scale: not_configured; detector: model_not_ready.',
      ),
      findsOneWidget,
    );
  });

  testWidgets(
    'live scan clearly reports that no devices or backend are connected',
    (tester) async {
      await tester.pumpWidget(SmartNutriApp(key: UniqueKey()));
      expect(find.text('Your plate, understood.'), findsOneWidget);
      await _tapVisible(tester, const ValueKey('open-fixture-preview'));
      expect(find.text('LOCAL PREVIEW'), findsOneWidget);
      expect(find.text('The local service is not connected'), findsOneWidget);
      expect(
        find.text(
          'No camera, scale, or account data is shown in this preview.',
        ),
        findsOneWidget,
      );

      await _tapVisible(tester, const ValueKey('scan-tab'));
      expect(find.text('Live session unavailable'), findsOneWidget);
      expect(
        find.text(
          'This app build has no API connection. It has not read from a camera or scale.',
        ),
        findsOneWidget,
      );
    },
  );

  testWidgets(
    'manual fixture flow saves an isolated diary entry without inventing nutrition',
    (tester) async {
      await tester.pumpWidget(SmartNutriApp(key: UniqueKey()));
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
        find.text('Nutrition is not calculated in fixture mode.'),
        findsOneWidget,
      );
      await _tapVisible(tester, const ValueKey('save-fixture-meal'));
      expect(find.text('Fixture meal saved'), findsOneWidget);

      await _tapVisible(tester, const ValueKey('diary-tab'));
      expect(
        find.text('Every item below is fixture data stored in memory only.'),
        findsOneWidget,
      );
      expect(find.text('Fixture meal 1'), findsOneWidget);
      expect(find.text('135 g'), findsOneWidget);
      expect(find.text('Nutrition was not calculated.'), findsOneWidget);
    },
  );

  testWidgets('fixture data can be reset and device states stay explicit', (
    tester,
  ) async {
    await tester.pumpWidget(SmartNutriApp(key: UniqueKey()));
    await _tapVisible(tester, const ValueKey('open-fixture-preview'));
    await _tapVisible(tester, const ValueKey('profile-tab'));
    expect(find.text('Not connected by this app build'), findsOneWidget);
    expect(find.text('No capture source configured'), findsOneWidget);
    expect(find.text('No scale source configured'), findsOneWidget);

    await _tapVisible(tester, const ValueKey('fixture-preview-from-profile'));
    await _tapVisible(tester, const ValueKey('profile-tab'));
    await _tapVisible(tester, const ValueKey('reset-fixture-data'));
    expect(find.text('LOCAL PREVIEW'), findsOneWidget);
    expect(find.text('No meal recorded'), findsOneWidget);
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
    expect(find.text('TODAY · LIVE ACCOUNT'), findsOneWidget);
    expect(find.text('40 kcal'), findsOneWidget);

    await _tapVisible(tester, const ValueKey('connected-diary-tab'));
    expect(find.text('Your diary.'), findsOneWidget);
    expect(find.text('100 g meal'), findsOneWidget);

    await _tapVisible(tester, const ValueKey('connected-profile-tab'));
    expect(find.text('Test Owner'), findsOneWidget);
    expect(find.text('owner@example.com'), findsOneWidget);
    await _tapVisible(tester, const ValueKey('connected-logout'));
    await tester.pumpAndSettle();
    expect(find.text('Your plate, understood.'), findsOneWidget);
    expect(api.loggedOut, isTrue);
  });
}

class _FakeApi extends Fake implements SmartNutriApi {
  String? _endpoint;
  bool loggedOut = false;
  int registrationCount = 0;
  String? registeredDisplayName;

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
  Future<ServiceHealth> health() async => const ServiceHealth(
    api: 'available',
    mode: 'production',
    camera: 'not_configured',
    scale: 'not_configured',
    detector: 'model_not_ready',
  );

  @override
  Future<GoalSettings> goals() async =>
      const GoalSettings(configured: false, timezoneName: 'Africa/Cairo');

  @override
  Future<GoalSettings> updateGoals(GoalUpdate values) async => GoalSettings(
    configured: true,
    timezoneName: values.timezoneName,
    energyKcal: values.energyKcal,
    proteinG: values.proteinG,
    carbohydrateG: values.carbohydrateG,
    fatG: values.fatG,
    fiberG: values.fiberG,
    sodiumMg: values.sodiumMg,
  );

  @override
  Future<DailySummary> dailySummary({
    DateTime? localDay,
    String? timezone,
  }) async => const DailySummary(
    localDay: '2026-12-09',
    timezoneName: 'Africa/Cairo',
    mealCount: 1,
    netMassG: 100,
    nutrientTotals: {'energy_kcal': 40},
    nutrientCoverageG: {},
    nutritionComplete: false,
  );

  @override
  Future<List<DeviceState>> devices() async => const [];

  @override
  Future<List<FoodCatalogItem>> catalog({
    String query = '',
    int limit = 50,
  }) async => const [];

  @override
  Future<MealSessionSnapshot?> currentSession() async => null;

  @override
  Future<List<SavedMeal>> history({int limit = 50, int offset = 0}) async => [
    _savedMeal(),
  ];

  @override
  Future<SavedMeal> meal(String mealId) async => _savedMeal(mealId: mealId);

  @override
  Future<List<MealEvent>> events(
    String sessionId, {
    int afterRevision = 0,
  }) async => const [];

  @override
  Future<MealSessionSnapshot> startSession(SessionStartCommand values) async =>
      _snapshot();

  @override
  Future<MealSessionSnapshot> acknowledgeTare(
    String sessionId,
    TareCommand values,
  ) async => _snapshot();

  @override
  Future<MealSessionSnapshot> submitObservation(
    String sessionId,
    MealObservationCommand values,
  ) async => _snapshot();

  @override
  Future<MealSessionSnapshot> resolveEvent(
    String sessionId,
    String eventId,
    EventResolutionCommand values,
  ) async => _snapshot();

  @override
  Future<SavedMeal> saveMeal(String sessionId, MealSaveCommand values) async =>
      _savedMeal();

  @override
  Future<SavedMeal> editMeal(String mealId, MealEditCommand values) async =>
      _savedMeal(mealId: mealId);

  @override
  Future<SavedMeal> deleteMeal(String mealId, MealDeleteCommand values) async =>
      _savedMeal(mealId: mealId);

  @override
  Stream<SessionUpdate> watchSession(
    String sessionId, {
    int maximumReconnects = 5,
  }) async* {}
}

MealSessionSnapshot _snapshot() => const MealSessionSnapshot(
  sessionId: 'session-1',
  userId: 'user-1',
  deviceId: 'scale-1',
  status: 'awaiting_tare',
  revision: 1,
  tareAcknowledged: false,
  netMassG: 0,
  unresolvedMassG: 0,
  attributedMassG: {},
);

SavedMeal _savedMeal({String mealId = 'meal-1'}) => SavedMeal(
  mealId: mealId,
  sessionId: 'session-1',
  revision: 2,
  savedAt: DateTime.utc(2026, 12, 9),
  timezoneName: 'Africa/Cairo',
  netMassG: 100,
  unresolvedMassG: 0,
  nutritionComplete: false,
  ingredients: const {
    'apple': MealIngredient(
      foodId: 'apple',
      massG: 100,
      nutritionVersion: 'v1',
      source: null,
      sourceRecordId: null,
      nutrientsPer100G: {},
      nutrientsTotal: {},
    ),
  },
  nutrientTotals: const {'energy_kcal': 40},
  nutrientCoverageG: const {'energy_kcal': 100},
  isDeleted: false,
);
