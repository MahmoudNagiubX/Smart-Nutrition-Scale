import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:smartnutri_app/src/api_client.dart';
import 'package:smartnutri_app/src/api_models.dart';

void main() {
  test('event resolution serializes signed mass allocation when provided', () {
    final partial = EventResolutionCommand(
      foodId: 'banana_raw',
      resolutionId: 'resolve-1',
      idempotencyKey: 'resolve-key-1',
      expectedRevision: 2,
      resolvedAt: DateTime.utc(2026, 12, 13),
      assignedMassG: -2.5,
    );
    expect(partial.toJson()['assigned_mass_g'], -2.5);

    final full = EventResolutionCommand(
      foodId: 'banana_raw',
      resolutionId: 'resolve-2',
      idempotencyKey: 'resolve-key-2',
      expectedRevision: 2,
      resolvedAt: DateTime.utc(2026, 12, 13),
    );
    expect(full.toJson().containsKey('assigned_mass_g'), isFalse);
  });

  test('plain HTTP outside explicit loopback is rejected', () async {
    final api = SmartNutriApiClient(tokenVault: _MemoryVault());
    expect(
      () => api.configureEndpoint('http://example.invalid:8000'),
      throwsA(isA<ApiClientException>()),
    );
    api.close();
  });

  test(
    'private LAN HTTP needs the compiled demo and an explicit toggle',
    () async {
      final api = SmartNutriApiClient(
        tokenVault: _MemoryVault(),
        allowInsecureLanDemo: true,
      );
      expect(
        () => api.configureEndpoint('http://192.168.1.20:8000'),
        throwsA(isA<ApiClientException>()),
      );
      api.setLanDemoHttpEnabled(true);
      await api.configureEndpoint('http://192.168.1.20:8000');
      expect(api.endpoint, 'http://192.168.1.20:8000/');
      await api.configureEndpoint('http://smartnutri-laptop.local:8000');
      expect(api.endpoint, 'http://smartnutri-laptop.local:8000/');
      expect(
        () => api.configureEndpoint('http://example.com:8000'),
        throwsA(isA<ApiClientException>()),
      );
    },
  );

  test(
    'LAN demo remains unavailable when it was not compiled into the app',
    () {
      final api = SmartNutriApiClient(tokenVault: _MemoryVault());
      expect(
        () => api.setLanDemoHttpEnabled(true),
        throwsA(isA<ApiClientException>()),
      );
    },
  );

  test(
    'live empty-plate tare is sent to the authenticated backend route',
    () async {
      final server = await HttpServer.bind(InternetAddress.loopbackIPv4, 0);
      Map<String, dynamic>? receivedCommand;
      String? receivedAuthorization;
      final serving = server.forEach((request) async {
        request.response.headers.contentType = ContentType.json;
        if (request.uri.path == '/api/v1/auth/login') {
          request.response.write(
            jsonEncode({
              'access_token': 'tare-test-token',
              'token_type': 'bearer',
              'expires_at': '2026-12-13T22:00:00Z',
              'user': {'user_id': 'user-1', 'email': 'owner@example.com'},
            }),
          );
        } else if (request.uri.path == '/api/v1/scan/live') {
          receivedAuthorization = request.headers.value(
            HttpHeaders.authorizationHeader,
          );
          receivedCommand = jsonDecode(
            await utf8.decoder.bind(request).join(),
          ) as Map<String, dynamic>;
          request.response.write(
            jsonEncode({
              'phase': 'connecting',
              'session': {
                'session_id': 'session-1',
                'user_id': 'user-1',
                'device_id': 'scale-1',
                'status': 'awaiting_tare',
                'revision': 1,
                'tare_acknowledged': false,
                'net_mass_g': 0.0,
                'unresolved_mass_g': 0.0,
                'attributed_mass_g': <String, double>{},
              },
            }),
          );
        } else {
          request.response.statusCode = HttpStatus.notFound;
          request.response.write('{}');
        }
        await request.response.close();
      });
      final api = SmartNutriApiClient(
        tokenVault: _MemoryVault(),
        allowInsecureLoopbackTest: true,
      );
      try {
        await api.configureEndpoint('http://127.0.0.1:${server.port}');
        await api.login('owner@example.com', 'secret');
        final result = await api.liveScan('tare_empty', sessionId: 'session-1');

        expect(result.phase, 'connecting');
        expect(result.session.sessionId, 'session-1');
        expect(receivedAuthorization, 'Bearer tare-test-token');
        expect(receivedCommand, {
          'action': 'tare_empty',
          'session_id': 'session-1',
        });
      } finally {
        api.close();
        await server.close(force: true);
        await serving;
      }
    },
  );

  test('active session parses ingredient nutrients and completeness', () {
    final snapshot = MealSessionSnapshot.fromJson({
      'session_id': 'session-1',
      'user_id': 'user-1',
      'device_id': 'scale-1',
      'status': 'ready',
      'revision': 3,
      'tare_acknowledged': true,
      'net_mass_g': 100,
      'unresolved_mass_g': 0,
      'attributed_mass_g': {'apple_raw': 100},
      'ingredients': {
        'apple_raw': {
          'food_id': 'apple_raw',
          'mass_g': 100,
          'nutrition_version': 'fdc-v1',
          'source': 'USDA_FDC',
          'source_record_id': '123',
          'nutrients_per_100g': {'energy_kcal': 52, 'protein_g': null},
          'nutrients_total': {'energy_kcal': 52, 'protein_g': null},
        },
      },
      'nutrient_totals': {'energy_kcal': 52, 'protein_g': null},
      'nutrient_coverage_g': {'energy_kcal': 100, 'protein_g': 0},
      'nutrition_complete': false,
    });

    expect(snapshot.ingredients['apple_raw']?.massG, 100);
    expect(snapshot.ingredients['apple_raw']?.energyKcal, 52);
    expect(
      snapshot.ingredients['apple_raw']?.nutrientsTotal['protein_g'],
      isNull,
    );
    expect(snapshot.nutrientTotals['energy_kcal'], 52);
    expect(snapshot.nutrientTotals['protein_g'], isNull);
    expect(snapshot.nutritionComplete, isFalse);
  });

  test('active session rejects a missing or non-finite measured mass', () {
    final base = <String, dynamic>{
      'session_id': 'session-1',
      'user_id': 'user-1',
      'device_id': 'scale-1',
      'status': 'ready',
      'revision': 3,
      'tare_acknowledged': true,
      'unresolved_mass_g': 0,
      'attributed_mass_g': <String, double>{},
    };

    expect(() => MealSessionSnapshot.fromJson(base), throwsFormatException);
    expect(
      () => MealSessionSnapshot.fromJson({...base, 'net_mass_g': double.nan}),
      throwsFormatException,
    );
  });

  test('login stores an origin-bound token, uses bearer headers and revokes it', () async {
    final requests = <String>[];
    Map<String, dynamic>? registrationBody;
    final server = await HttpServer.bind(InternetAddress.loopbackIPv4, 0);
    final serving = server.forEach((request) async {
      requests.add(
        '${request.method} ${request.uri.path} ${request.headers.value(HttpHeaders.authorizationHeader) ?? ''}',
      );
      request.response.headers.contentType = ContentType.json;
      switch (request.uri.path) {
        case '/api/v1/auth/register':
          registrationBody = jsonDecode(
            await utf8.decoder.bind(request).join(),
          ) as Map<String, dynamic>;
          request.response.statusCode = HttpStatus.accepted;
          request.response.write(
            jsonEncode({
              'message':
                  'If registration can be completed, sign in to continue.',
            }),
          );
          break;
        case '/api/v1/auth/login':
          request.response.statusCode = HttpStatus.ok;
          request.response.write(
            jsonEncode({
              'access_token': 'opaque-test-token',
              'token_type': 'bearer',
              'expires_at': '2026-12-06T22:00:00Z',
              'user': {
                'user_id': 'user-1',
                'email': 'owner@example.com',
                'display_name': 'Karim Nagiub',
              },
            }),
          );
          break;
        case '/api/v1/auth/me':
          expect(
            request.headers.value(HttpHeaders.authorizationHeader),
            'Bearer opaque-test-token',
          );
          request.response.statusCode = HttpStatus.ok;
          request.response.write(
            jsonEncode({
              'user_id': 'user-1',
              'email': 'owner@example.com',
              'display_name': 'Karim Nagiub',
            }),
          );
          break;
        case '/api/v1/health':
          request.response.statusCode = HttpStatus.ok;
          request.response.write(
            jsonEncode({
              'api': 'available',
              'mode': 'fixture',
              'host': 'loopback',
              'camera': 'not_configured',
              'scale': 'not_configured',
              'detector': 'model_not_ready',
            }),
          );
          break;
        case '/api/v1/goals':
          request.response.statusCode = HttpStatus.ok;
          request.response.write(
            jsonEncode({
              'user_id': 'user-1',
              'configured': true,
              'timezone_name': 'Africa/Cairo',
              'energy_kcal': 1800.0,
              'protein_g': 90.0,
              'carbohydrate_g': null,
              'fat_g': null,
              'fiber_g': null,
              'sodium_mg': null,
              'updated_at': '2026-12-09T10:00:00Z',
            }),
          );
          break;
        case '/api/v1/diary/daily':
          request.response.statusCode = HttpStatus.ok;
          request.response.write(
            jsonEncode({
              'local_day': '2026-12-09',
              'timezone_name': 'Africa/Cairo',
              'meal_count': 1,
              'net_mass_g': 100.0,
              'nutrient_totals': {'energy_kcal': 52.0, 'protein_g': null},
              'nutrient_coverage_g': {'energy_kcal': 100.0},
              'nutrition_complete': false,
            }),
          );
          break;
        case '/api/v1/devices':
          request.response.statusCode = HttpStatus.ok;
          request.response.write(
            jsonEncode([
              {'device_id': 'scale-1', 'state': 'registered_offline'},
            ]),
          );
          break;
        case '/api/v1/catalog':
          request.response.statusCode = HttpStatus.ok;
          request.response.write(
            jsonEncode([
              {
                'food_id': 'apple_raw',
                'nutrition_version': 'fdc-1',
                'source': 'USDA_FDC',
                'source_record_id': '123',
                'nutrients_per_100g': {'energy_kcal': 52.0},
              },
            ]),
          );
          break;
        case '/api/v1/sessions/current':
          request.response.statusCode = HttpStatus.ok;
          request.response.write('null');
          break;
        case '/api/v1/diary':
          request.response.statusCode = HttpStatus.ok;
          request.response.write(
            jsonEncode([
              {
                'meal_id': 'meal-1',
                'session_id': 'session-1',
                'user_id': 'user-1',
                'revision': 2,
                'saved_at': '2026-12-09T10:00:00Z',
                'timezone_name': 'Africa/Cairo',
                'net_mass_g': 100.0,
                'unresolved_mass_g': 0.0,
                'ingredients': {
                  'apple_raw': {
                    'food_id': 'apple_raw',
                    'mass_g': 100.0,
                    'nutrition_version': 'fdc-1',
                    'source': 'USDA_FDC',
                    'source_record_id': '123',
                    'nutrients_per_100g': {'energy_kcal': 52.0},
                    'nutrients_total': {'energy_kcal': 52.0},
                  },
                },
                'nutrient_totals': {'energy_kcal': 52.0},
                'nutrient_coverage_g': {'energy_kcal': 100.0},
                'nutrition_complete': false,
                'is_deleted': false,
              },
            ]),
          );
          break;
        case '/api/v1/sessions/session-1/events':
          request.response.statusCode = HttpStatus.ok;
          request.response.write(
            jsonEncode([
              {
                'event_id': 'event-1',
                'kind': 'addition',
                'status': 'committed',
                'food_id': 'apple_raw',
                'delta_mass_g': 100.0,
                'revision': 2,
                'resolves_event_id': null,
              },
            ]),
          );
          break;
        case '/api/v1/auth/logout':
          expect(
            request.headers.value(HttpHeaders.authorizationHeader),
            'Bearer opaque-test-token',
          );
          request.response.statusCode = HttpStatus.noContent;
          break;
        default:
          request.response.statusCode = HttpStatus.notFound;
          request.response.write('{}');
          break;
      }
      await request.response.close();
    });
    final vault = _MemoryVault();
    final api = SmartNutriApiClient(
      tokenVault: vault,
      allowInsecureLoopbackTest: true,
    );
    try {
      await api.configureEndpoint('http://127.0.0.1:${server.port}');
      final user = await api.login('owner@example.com', 'secret');
      expect(user.email, 'owner@example.com');
      expect(user.displayName, 'Karim Nagiub');
      expect(
        (await api.register(
          'new@example.com',
          'long enough password',
          displayName: ' New User ',
        )).message,
        contains('sign in'),
      );
      expect(registrationBody?['display_name'], 'New User');
      expect((await api.health()).detector, 'model_not_ready');
      expect((await api.goals()).energyKcal, 1800);
      final daily = await api.dailySummary();
      expect(daily.energyKcal, 52);
      expect(daily.nutrientTotals['protein_g'], isNull);
      expect((await api.devices()).single.deviceId, 'scale-1');
      expect((await api.catalog()).single.foodId, 'apple_raw');
      expect(await api.currentSession(), isNull);
      final meals = await api.history();
      expect(meals.single.ingredients['apple_raw']?.sourceRecordId, '123');
      expect((await api.events('session-1')).single.deltaMassG, 100);
      expect(vault.value?.origin, 'http://127.0.0.1:${server.port}');
      expect(vault.value?.token, 'opaque-test-token');
      final profile = await api.me();
      expect(profile.userId, 'user-1');
      expect(profile.displayName, 'Karim Nagiub');
      await api.logout();
      expect(vault.value, isNull);
      expect(
        requests,
        contains('GET /api/v1/auth/me Bearer opaque-test-token'),
      );
      expect(
        requests,
        contains('POST /api/v1/auth/logout Bearer opaque-test-token'),
      );
      expect(requests.every((entry) => !entry.contains('?')), isTrue);
    } finally {
      api.close();
      await server.close(force: true);
      await serving;
    }
  });

  test(
    'detectFrame submits authenticated image bytes and parses detections',
    () async {
      final seen = <String, Object?>{};
      final server = await HttpServer.bind(InternetAddress.loopbackIPv4, 0);
      final serving = server.forEach((request) async {
        request.response.headers.contentType = ContentType.json;
        if (request.uri.path == '/api/v1/auth/login') {
          request.response.write(
            jsonEncode({
              'access_token': 'model-test-token',
              'token_type': 'bearer',
              'expires_at': '2026-12-13T22:00:00Z',
              'user': {'user_id': 'user-1', 'email': 'owner@example.com'},
            }),
          );
        } else if (request.uri.path == '/api/v1/detections') {
          seen['method'] = request.method;
          seen['authorization'] = request.headers.value(
            HttpHeaders.authorizationHeader,
          );
          seen['content_type'] = request.headers.value(
            HttpHeaders.contentTypeHeader,
          );
          seen['query'] = request.uri.queryParameters;
          seen['body'] = await request.fold<List<int>>(
            <int>[],
            (bytes, chunk) => bytes..addAll(chunk),
          );
          request.response.write(
            jsonEncode({
              'frame_id': 'frame-7',
              'event_id': 'event-7',
              'taxonomy_version': 'myfoodrepo-v2.1-83-supported-r1',
              'width': 128,
              'height': 128,
              'preprocessing_profile': 'standard',
              'preprocessing_duration_ms': 3.5,
              'inference_duration_ms': 25.0,
              'result_status': 'supported_foods_detected',
              'detections': [
                {
                  'canonical_food_id': 'myfoodrepo-v2.1:apple',
                  'bbox_xyxy': [2, 3, 90, 100],
                  'score': 0.91,
                  'frame_id': 'frame-7',
                  'captured_at': '2026-12-13T14:00:00Z',
                },
              ],
            }),
          );
        } else {
          request.response.statusCode = HttpStatus.notFound;
          request.response.write('{}');
        }
        await request.response.close();
      });
      final api = SmartNutriApiClient(
        tokenVault: _MemoryVault(),
        allowInsecureLoopbackTest: true,
      );
      try {
        await api.configureEndpoint('http://127.0.0.1:${server.port}');
        await api.login('owner@example.com', 'secret');
        final result = await api.detectFrame(
          imageBytes: const [0xff, 0xd8, 0xff, 0xd9],
          contentType: 'image/jpeg',
          frameId: 'frame-7',
          deviceId: 'camera-1',
          sessionId: 'session-7',
          eventId: 'event-7',
          sequence: 7,
          capturedAt: DateTime.utc(2026, 12, 13, 14),
          width: 128,
          height: 128,
        );
        expect(result.resultStatus, 'supported_foods_detected');
        expect(result.detections.single.foodId, 'myfoodrepo-v2.1:apple');
        expect(result.detections.single.bboxXyxy, [2, 3, 90, 100]);
        expect(seen['method'], 'POST');
        expect(seen['authorization'], 'Bearer model-test-token');
        expect(seen['content_type'], 'image/jpeg');
        expect(seen['body'], [0xff, 0xd8, 0xff, 0xd9]);
        expect((seen['query'] as Map<String, String>)['sequence'], '7');
      } finally {
        api.close();
        await server.close(force: true);
        await serving;
      }
    },
  );

  test(
    'live websocket updates are typed and revisions remain ordered',
    () async {
      final server = await HttpServer.bind(InternetAddress.loopbackIPv4, 0);
      final serving = server.forEach((request) async {
        if (request.uri.path == '/api/v1/auth/login') {
          request.response.headers.contentType = ContentType.json;
          request.response.write(
            jsonEncode({
              'access_token': 'socket-test-token',
              'token_type': 'bearer',
              'expires_at': '2026-12-09T22:00:00Z',
              'user': {'user_id': 'user-1', 'email': 'owner@example.com'},
            }),
          );
          await request.response.close();
          return;
        }
        final socket = await WebSocketTransformer.upgrade(request);
        socket.add(
          jsonEncode({
            'type': 'snapshot',
            'revision': 1,
            'data': {
              'session_id': 'session-1',
              'user_id': 'user-1',
              'device_id': 'scale-1',
              'status': 'awaiting_tare',
              'revision': 1,
              'tare_acknowledged': false,
              'net_mass_g': 0.0,
              'unresolved_mass_g': 0.0,
              'attributed_mass_g': {},
            },
          }),
        );
        socket.add(
          jsonEncode({
            'type': 'event',
            'revision': 2,
            'data': {
              'event_id': 'event-1',
              'kind': 'addition',
              'status': 'committed',
              'food_id': 'apple_raw',
              'delta_mass_g': 80.0,
              'revision': 2,
            },
          }),
        );
        await socket.done;
      });
      final api = SmartNutriApiClient(
        tokenVault: _MemoryVault(),
        allowInsecureLoopbackTest: true,
      );
      final received = <SessionUpdate>[];
      final ready = Completer<void>();
      try {
        await api.configureEndpoint('http://127.0.0.1:${server.port}');
        await api.login('owner@example.com', 'secret');
        final subscription = api.watchSession('session-1').listen((update) {
          received.add(update);
          if (received.length == 2 && !ready.isCompleted) ready.complete();
        }, onError: ready.completeError);
        await ready.future.timeout(const Duration(seconds: 5));
        await subscription.cancel();
        expect(received.map((item) => item.type), ['snapshot', 'event']);
        expect(received.map((item) => item.revision), [1, 2]);
        expect(received.last.event?.foodId, 'apple_raw');
      } finally {
        api.close();
        await server.close(force: true);
        await serving;
      }
    },
  );
}

class _MemoryVault implements SecureTokenVault {
  StoredCredential? value;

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
}
