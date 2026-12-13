import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:smartnutri_app/src/api_client.dart';
import 'package:smartnutri_app/src/api_models.dart';
import 'package:smartnutri_app/src/secure_token_vault.dart';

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
      await api.setLanDemoHttpEnabled(true);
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
        socket.add(
          jsonEncode({
            'type': 'weight',
            'revision': 1,
            'data': {
              'state': 'ready',
              'weight': {
                'calibrated_grams': 999.0,
                'stability_state': 'stable',
                'tare_status': 'tared',
                'boot_id': 'boot-1',
                'sequence': 1,
                'host_received_at': '2026-12-13T18:00:00Z',
              },
            },
          }),
        );
        socket.add(
          jsonEncode({
            'type': 'weight',
            'revision': 2,
            'data': {
              'state': 'ready',
              'weight': {
                'calibrated_grams': -12.4,
                'stability_state': 'unstable',
                'tare_status': 'tared',
                'boot_id': 'boot-1',
                'sequence': 2,
                'host_received_at': '2026-12-13T18:00:01Z',
              },
            },
          }),
        );
        socket.add(
          jsonEncode({
            'type': 'weight',
            'revision': 2,
            'data': {'state': 'offline', 'weight': null},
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
          if (received.length == 4 && !ready.isCompleted) ready.complete();
        }, onError: ready.completeError);
        await ready.future.timeout(const Duration(seconds: 5));
        await subscription.cancel();
        expect(received.map((item) => item.type), [
          'snapshot',
          'event',
          'weight',
          'weight',
        ]);
        expect(received.map((item) => item.revision), [1, 2, 2, 2]);
        expect(received[1].event?.foodId, 'apple_raw');
        expect(received[2].weight?.state, 'ready');
        expect(received[2].weight?.weight?.calibratedGrams, -12.4);
        expect(received[2].weight?.weight?.bootId, 'boot-1');
        expect(received[2].weight?.weight?.sequence, 2);
        expect(received[3].weight?.state, 'offline');
        expect(received[3].weight?.weight, isNull);
      } finally {
        api.close();
        await server.close(force: true);
        await serving;
      }
    },
  );

  test('SessionUpdate.fromJson parses signed weight and unavailable states', () {
    final readyUpdate = SessionUpdate.fromJson({
      'type': 'weight',
      'revision': 3,
      'data': {
        'state': 'ready',
        'weight': {
          'device_id': 'scale-1',
          'boot_id': 'boot-42',
          'sequence': 17,
          'device_monotonic_ms': 4200,
          'host_received_at': '2026-12-13T18:05:00Z',
          'raw_counts': 12345,
          'filtered_counts': 12344.5,
          'calibrated_grams': -18.75,
          'stability_state': 'stable',
          'calibration_status': 'calibrated',
          'calibration_version': 'cal-1',
          'tare_status': 'tared',
        },
      },
    });
    expect(readyUpdate.type, 'weight');
    expect(readyUpdate.revision, 3);
    expect(readyUpdate.weight?.isReady, isTrue);
    expect(readyUpdate.weight?.weight?.calibratedGrams, -18.75);
    expect(readyUpdate.weight?.weight?.stabilityState, 'stable');
    expect(readyUpdate.weight?.weight?.tareStatus, 'tared');
    expect(readyUpdate.weight?.weight?.bootId, 'boot-42');
    expect(readyUpdate.weight?.weight?.sequence, 17);
    expect(
      readyUpdate.weight?.weight?.hostReceivedAt,
      DateTime.parse('2026-12-13T18:05:00Z'),
    );

    for (final state in [
      'offline',
      'calibration_required',
      'not_configured',
    ]) {
      final unavailable = SessionUpdate.fromJson({
        'type': 'weight',
        'revision': 4,
        'data': {'state': state, 'weight': null},
      });
      expect(unavailable.type, 'weight');
      expect(unavailable.revision, 4);
      expect(unavailable.weight?.state, state);
      expect(unavailable.weight?.isReady, isFalse);
      expect(unavailable.weight?.weight, isNull);
    }

    expect(
      () => SessionUpdate.fromJson({
        'type': 'weight',
        'revision': 4,
        'data': {'state': 'ready', 'weight': null},
      }),
      throwsFormatException,
    );
    expect(
      () => SessionUpdate.fromJson({
        'type': 'weight',
        'revision': 4,
        'data': {'state': 'unknown_state', 'weight': null},
      }),
      throwsFormatException,
    );
  });

  test(
    'restoreSession restores endpoint from existing credential and enforces HTTPS in release mode',
    () async {
      final server = await HttpServer.bind(InternetAddress.loopbackIPv4, 0);
      final serving = server.forEach((request) async {
        expect(
          request.headers.value(HttpHeaders.authorizationHeader),
          'Bearer saved-token',
        );
        request.response.statusCode = 200;
        request.response.headers.contentType = ContentType.json;
        request.response.write(
          jsonEncode({'user_id': 'user-1', 'email': 'owner@example.com'}),
        );
        await request.response.close();
      });
      final vault = _MemoryVault()
        ..value = StoredCredential(
          origin: 'http://127.0.0.1:${server.port}',
          token: 'saved-token',
        );
      final api = SmartNutriApiClient(
        tokenVault: vault,
        allowInsecureLoopbackTest: true,
      );
      final releaseApi = SmartNutriApiClient(tokenVault: vault);
      try {
        expect(api.endpoint, isNull);
        final restored = await api.restoreSession();
        expect(restored?.email, 'owner@example.com');
        expect(api.endpoint, 'http://127.0.0.1:${server.port}/');

        // Release client continues to reject HTTP origins during restore.
        await expectLater(
          releaseApi.restoreSession(),
          throwsA(
            isA<ApiClientException>().having(
              (error) => error.code,
              'code',
              'https_required',
            ),
          ),
        );
        expect(releaseApi.endpoint, isNull);
      } finally {
        api.close();
        releaseApi.close();
        await server.close(force: true);
        await serving;
      }
    },
  );

  test(
    'LAN demo HTTP opt-in persists across restarts and restores before endpoint validation',
    () async {
      final vault = _MemoryVault();
      final http = _StubMeHttpClient('http://192.168.1.20:8000');
      final firstClient = SmartNutriApiClient(
        tokenVault: vault,
        allowInsecureLanDemo: true,
        httpClient: http,
      );
      await firstClient.setLanDemoHttpEnabled(true);
      await firstClient.configureEndpoint('http://192.168.1.20:8000');
      vault.value = const StoredCredential(
        origin: 'http://192.168.1.20:8000',
        token: 'lan-token',
      );
      firstClient.close();

      final restoredForConfig = SmartNutriApiClient(
        tokenVault: vault,
        allowInsecureLanDemo: true,
        httpClient: http,
      );
      await restoredForConfig.configureEndpoint('http://192.168.1.20:8000');
      expect(restoredForConfig.lanDemoHttpEnabled, isTrue);
      expect(restoredForConfig.endpoint, 'http://192.168.1.20:8000/');
      restoredForConfig.close();

      final restoredSessionClient = SmartNutriApiClient(
        tokenVault: vault,
        allowInsecureLanDemo: true,
        httpClient: http,
      );
      final user = await restoredSessionClient.restoreSession();
      expect(user?.email, 'owner@example.com');
      expect(restoredSessionClient.lanDemoHttpEnabled, isTrue);
      expect(restoredSessionClient.endpoint, 'http://192.168.1.20:8000/');
      restoredSessionClient.close();
    },
  );

  test(
    'LAN demo HTTP opt-out persists and rejects previously saved LAN HTTP credentials',
    () async {
      final vault = _MemoryVault()
        ..value = const StoredCredential(
          origin: 'http://192.168.1.20:8000',
          token: 'lan-token',
        );
      final firstClient = SmartNutriApiClient(
        tokenVault: vault,
        allowInsecureLanDemo: true,
      );
      await firstClient.setLanDemoHttpEnabled(true);
      await firstClient.setLanDemoHttpEnabled(false);
      firstClient.close();

      final restartedClient = SmartNutriApiClient(
        tokenVault: vault,
        allowInsecureLanDemo: true,
      );
      await expectLater(
        restartedClient.restoreSession(),
        throwsA(
          isA<ApiClientException>().having(
            (error) => error.code,
            'code',
            'https_required',
          ),
        ),
      );
      expect(restartedClient.lanDemoHttpEnabled, isFalse);
      expect(restartedClient.endpoint, isNull);
      restartedClient.close();
    },
  );

  test(
    'non-demo/release client ignores persisted LAN opt-in and rejects LAN HTTP',
    () async {
      final vault = _MemoryVault()
        ..lanDemoEnabled = true
        ..value = const StoredCredential(
          origin: 'http://192.168.1.20:8000',
          token: 'lan-token',
        );
      final releaseClient = SmartNutriApiClient(tokenVault: vault);
      await expectLater(
        releaseClient.restoreSession(),
        throwsA(
          isA<ApiClientException>().having(
            (error) => error.code,
            'code',
            'https_required',
          ),
        ),
      );
      expect(releaseClient.lanDemoHttpEnabled, isFalse);
      expect(releaseClient.endpoint, isNull);
      await expectLater(
        releaseClient.setLanDemoHttpEnabled(true),
        throwsA(
          isA<ApiClientException>().having(
            (error) => error.code,
            'code',
            'lan_demo_unavailable',
          ),
        ),
      );
      releaseClient.close();
    },
  );

  test(
    'AndroidSecureTokenVault reads legacy credentials when LAN setting is absent',
    () async {
      TestWidgetsFlutterBinding.ensureInitialized();
      const channel = MethodChannel('org.smartnutri/secure_token_vault');
      bool? persistedLanSetting;
      TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
          .setMockMethodCallHandler(channel, (call) async {
            switch (call.method) {
              case 'read':
                return {
                  'origin': 'https://legacy.example:8000',
                  'token': 'legacy-token',
                };
              case 'readLanDemoHttpEnabled':
                return persistedLanSetting;
              case 'writeLanDemoHttpEnabled':
                persistedLanSetting =
                    (call.arguments as Map<Object?, Object?>)['enabled']
                        as bool;
                return null;
              default:
                return null;
            }
          });
      addTearDown(
        () => TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
            .setMockMethodCallHandler(channel, null),
      );

      const vault = AndroidSecureTokenVault();
      final legacy = await vault.read();
      expect(legacy?.origin, 'https://legacy.example:8000');
      expect(legacy?.token, 'legacy-token');
      expect(await vault.readLanDemoHttpEnabled(), isFalse);

      await vault.writeLanDemoHttpEnabled(true);
      expect(await vault.readLanDemoHttpEnabled(), isTrue);
      await vault.writeLanDemoHttpEnabled(false);
      expect(await vault.readLanDemoHttpEnabled(), isFalse);
    },
  );
}

class _MemoryVault implements SecureTokenVault {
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

class _StubMeHttpClient implements HttpClient {
  _StubMeHttpClient(this.expectedOrigin);

  final String expectedOrigin;

  @override
  Duration? connectionTimeout;

  @override
  Duration idleTimeout = const Duration(seconds: 15);

  @override
  String Function(Uri url)? findProxy;

  @override
  Future<HttpClientRequest> openUrl(String method, Uri url) async {
    expect(method, 'GET');
    expect(url.toString(), '$expectedOrigin/api/v1/auth/me');
    return _StubHttpClientRequest();
  }

  @override
  void close({bool force = false}) {}

  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

class _StubHttpClientRequest implements HttpClientRequest {
  @override
  bool followRedirects = false;

  @override
  final HttpHeaders headers = _StubHttpHeaders();

  @override
  Future<HttpClientResponse> close() async => _StubHttpClientResponse();

  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

class _StubHttpHeaders implements HttpHeaders {
  @override
  void set(String name, Object value, {bool preserveHeaderCase = false}) {}

  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

class _StubHttpClientResponse extends Stream<List<int>>
    implements HttpClientResponse {
  final List<int> _body = utf8.encode(
    jsonEncode({'user_id': 'user-1', 'email': 'owner@example.com'}),
  );

  @override
  int get statusCode => 200;

  @override
  StreamSubscription<List<int>> listen(
    void Function(List<int> event)? onData, {
    Function? onError,
    void Function()? onDone,
    bool? cancelOnError,
  }) => Stream<List<int>>.value(_body).listen(
    onData,
    onError: onError,
    onDone: onDone,
    cancelOnError: cancelOnError,
  );

  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}
