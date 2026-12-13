import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'dart:math' as math;

import 'package:flutter/foundation.dart' show kReleaseMode;

import 'api_models.dart';

class ApiClientException implements Exception {
  const ApiClientException(this.statusCode, this.code, this.message);

  final int statusCode;
  final String code;
  final String message;

  @override
  String toString() => message;
}

class StoredCredential {
  const StoredCredential({required this.origin, required this.token});

  final String origin;
  final String token;
}

abstract interface class SecureTokenVault {
  Future<StoredCredential?> read();
  Future<void> write(StoredCredential credential);
  Future<void> clear();
  Future<bool> readLanDemoHttpEnabled();
  Future<void> writeLanDemoHttpEnabled(bool enabled);
}

typedef LiveResult = ({String phase, MealSessionSnapshot session});

abstract interface class SmartNutriApi {
  Future<void> discardScan(MealSessionSnapshot session);
  Future<LiveResult> liveScan(String action, {String? sessionId});
  String? get endpoint;
  Future<void> configureEndpoint(String endpoint);
  Future<ApiUser?> restoreSession();
  Future<RegistrationResult> register(
    String email,
    String password, {
    String? displayName,
  });
  Future<ApiUser> login(String email, String password);
  Future<void> logout();
  Future<ApiUser> me();
  Future<ServiceHealth> health();
  Future<FrameInference> detectFrame({
    required List<int> imageBytes,
    required String contentType,
    required String frameId,
    required String deviceId,
    required String sessionId,
    required String eventId,
    required int sequence,
    required DateTime capturedAt,
    int? width,
    int? height,
  });
  Future<GoalSettings> goals();
  Future<GoalSettings> updateGoals(GoalUpdate values);
  Future<DailySummary> dailySummary({DateTime? localDay, String? timezone});
  Future<List<DeviceState>> devices();
  Future<void> registerDevice(String deviceId);
  Future<List<FoodCatalogItem>> catalog({String query = '', int limit = 50});
  Future<MealSessionSnapshot?> currentSession();
  Future<List<SavedMeal>> history({int limit = 50, int offset = 0});
  Future<SavedMeal> meal(String mealId);
  Future<List<MealEvent>> events(String sessionId, {int afterRevision = 0});
  Future<MealSessionSnapshot> startSession(SessionStartCommand values);
  Future<MealSessionSnapshot> acknowledgeTare(
    String sessionId,
    TareCommand values,
  );
  Future<MealSessionSnapshot> submitObservation(
    String sessionId,
    MealObservationCommand values,
  );
  Future<MealSessionSnapshot> resolveEvent(
    String sessionId,
    String eventId,
    EventResolutionCommand values,
  );
  Future<SavedMeal> saveMeal(String sessionId, MealSaveCommand values);
  Future<SavedMeal> editMeal(String mealId, MealEditCommand values);
  Future<SavedMeal> deleteMeal(String mealId, MealDeleteCommand values);
  Stream<SessionUpdate> watchSession(
    String sessionId, {
    int maximumReconnects = 5,
  });
}

class SmartNutriApiClient implements SmartNutriApi {
  @override
  Future<void> discardScan(MealSessionSnapshot session) async {
    final key = 'cancel-${session.sessionId}-${session.revision}';
    await _request(
      'POST',
      '/api/v1/sessions/${Uri.encodeComponent(session.sessionId)}/invalidate',
      authenticated: true,
      body: {
        'reason': 'owner_cancelled',
        'event_id': key,
        'idempotency_key': key,
        'expected_revision': session.revision,
        'occurred_at': DateTime.now().toUtc().toIso8601String(),
      },
    );
  }

  @override
  Future<LiveResult> liveScan(String action, {String? sessionId}) async {
    final result = await _request(
      'POST',
      '/api/v1/scan/live',
      authenticated: true,
      body: {'action': action, if (sessionId != null) 'session_id': sessionId},
    );
    final session = MealSessionSnapshot.fromJson(
      result['session'] as Map<String, dynamic>,
    );
    if (sessionId != null && session.sessionId != sessionId) {
      throw const FormatException('Unexpected scale session');
    }
    return (phase: result['phase'] as String, session: session);
  }

  SmartNutriApiClient({
    required SecureTokenVault tokenVault,
    bool allowInsecureLoopbackTest = false,
    bool allowInsecureLanDemo = false,
    HttpClient? httpClient,
  }) : _tokenVault = tokenVault,
       _allowInsecureLoopbackTest = allowInsecureLoopbackTest && !kReleaseMode,
       _allowInsecureLanDemo = allowInsecureLanDemo && !kReleaseMode,
       _http = httpClient ?? HttpClient() {
    _http.connectionTimeout = const Duration(seconds: 5);
    _http.idleTimeout = const Duration(seconds: 15);
    _http.findProxy = (_) => 'DIRECT';
  }

  static const int _maximumResponseBytes = 1 << 20;
  static const Duration _requestTimeout = Duration(seconds: 10);

  final SecureTokenVault _tokenVault;
  final bool _allowInsecureLoopbackTest;
  final bool _allowInsecureLanDemo;
  final HttpClient _http;
  bool _lanDemoHttpEnabled = false;
  bool _lanDemoSettingLoaded = false;
  Uri? _baseUri;
  String? _accessToken;

  bool get lanDemoAvailable => _allowInsecureLanDemo;
  bool get lanDemoHttpEnabled => _lanDemoHttpEnabled;

  Future<bool> loadLanDemoHttpEnabled() async {
    await _ensureLanDemoHttpLoaded();
    return _lanDemoHttpEnabled;
  }

  Future<void> _ensureLanDemoHttpLoaded() async {
    if (_lanDemoSettingLoaded) return;
    if (!_allowInsecureLanDemo) {
      _lanDemoHttpEnabled = false;
      _lanDemoSettingLoaded = true;
      return;
    }
    try {
      _lanDemoHttpEnabled = await _tokenVault.readLanDemoHttpEnabled();
    } catch (_) {
      _lanDemoHttpEnabled = false;
    }
    _lanDemoSettingLoaded = true;
  }

  Future<void> setLanDemoHttpEnabled(bool enabled) async {
    if (enabled && !_allowInsecureLanDemo) {
      throw const ApiClientException(
        0,
        'lan_demo_unavailable',
        'LAN demo HTTP is available only in a debug build created for the local demo.',
      );
    }
    if (!_allowInsecureLanDemo) {
      _lanDemoHttpEnabled = false;
      _lanDemoSettingLoaded = true;
      return;
    }
    try {
      await _tokenVault.writeLanDemoHttpEnabled(enabled);
      _lanDemoHttpEnabled = enabled;
      _lanDemoSettingLoaded = true;
    } catch (_) {
      throw const ApiClientException(
        0,
        'secure_storage_unavailable',
        'Secure token storage is unavailable on this device.',
      );
    }
  }

  @override
  String? get endpoint => _baseUri?.toString();

  @override
  Future<void> configureEndpoint(String endpoint) async {
    final parsed = Uri.tryParse(endpoint.trim());
    if (parsed == null ||
        !parsed.hasAuthority ||
        parsed.host.isEmpty ||
        parsed.userInfo.isNotEmpty ||
        parsed.hasQuery ||
        parsed.hasFragment ||
        (parsed.path.isNotEmpty && parsed.path != '/')) {
      throw const ApiClientException(
        0,
        'invalid_endpoint',
        'Enter a service origin such as https://device.example:8000.',
      );
    }
    await _ensureLanDemoHttpLoaded();
    final secure = parsed.scheme == 'https';
    final loopbackHost = _isLoopbackHost(parsed.host);
    final emulatorAlias = parsed.host == '10.0.2.2';
    final lanDemoHost = _isPrivateLanHost(parsed.host);
    if (!secure &&
        !((_allowInsecureLoopbackTest && (loopbackHost || emulatorAlias)) ||
            (_allowInsecureLanDemo && _lanDemoHttpEnabled && lanDemoHost))) {
      throw const ApiClientException(
        0,
        'https_required',
        'Use HTTPS, or enable the private LAN demo in its debug build and enter a private IPv4 or .local address.',
      );
    }
    if (parsed.scheme != 'https' && parsed.scheme != 'http') {
      throw const ApiClientException(
        0,
        'invalid_endpoint',
        'The service URL must use HTTPS.',
      );
    }
    _baseUri = parsed.replace(path: '/', query: null, fragment: null);
    _accessToken = null;
  }

  static bool _isLoopbackHost(String host) {
    final normalized = host.toLowerCase();
    if (normalized == 'localhost' || normalized == '::1') return true;
    final parts = normalized.split('.');
    if (parts.length == 4 && parts.first == '127') {
      return parts.every((part) {
        final value = int.tryParse(part);
        return value != null && value >= 0 && value <= 255;
      });
    }
    return false;
  }

  static bool _isPrivateLanHost(String host) {
    final normalized = host.toLowerCase();
    if (normalized.endsWith('.local') &&
        RegExp(
          r'^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)*\.local$',
        ).hasMatch(normalized)) {
      return true;
    }
    final parts = normalized.split('.');
    if (parts.length != 4) return false;
    final values = <int>[];
    for (final part in parts) {
      final value = int.tryParse(part);
      if (value == null || value < 0 || value > 255) return false;
      values.add(value);
    }
    return values[0] == 10 ||
        (values[0] == 172 && values[1] >= 16 && values[1] <= 31) ||
        (values[0] == 192 && values[1] == 168);
  }

  Uri _uri(String path, [Map<String, String>? query]) {
    final base = _baseUri;
    if (base == null) {
      throw const ApiClientException(
        0,
        'service_not_configured',
        'Enter the SmartNutri service address first.',
      );
    }
    return base.resolve(path).replace(queryParameters: query);
  }

  @override
  Future<ApiUser?> restoreSession() async {
    await _ensureLanDemoHttpLoaded();
    final saved = await _tokenVault.read();
    if (saved == null) return null;
    if (_baseUri == null) {
      await configureEndpoint(saved.origin);
    }
    final base = _baseUri;
    if (base == null || saved.origin != base.origin) return null;
    _accessToken = saved.token;
    try {
      return await me();
    } on ApiClientException catch (error) {
      _accessToken = null;
      if (error.statusCode == 401) await _tokenVault.clear();
      return null;
    }
  }

  @override
  Future<RegistrationResult> register(
    String email,
    String password, {
    String? displayName,
  }) async {
    final body = <String, Object?>{'email': email, 'password': password};
    if (displayName != null) body['display_name'] = displayName.trim();
    return RegistrationResult.fromJson(
      await _request('POST', '/api/v1/auth/register', body: body),
    );
  }

  @override
  Future<ApiUser> login(String email, String password) async {
    final base = _baseUri;
    if (base == null) {
      throw const ApiClientException(
        0,
        'service_not_configured',
        'Enter the SmartNutri service address first.',
      );
    }
    final result = await _request(
      'POST',
      '/api/v1/auth/login',
      body: {'email': email, 'password': password},
    );
    final token = result['access_token'];
    final user = result['user'];
    if (token is! String || token.isEmpty || user is! Map<String, dynamic>) {
      throw const ApiClientException(
        502,
        'invalid_response',
        'The service returned an invalid login response.',
      );
    }
    try {
      await _tokenVault.write(
        StoredCredential(origin: base.origin, token: token),
      );
      _accessToken = token;
    } catch (_) {
      try {
        await _request('POST', '/api/v1/auth/logout', bearerOverride: token);
      } catch (_) {
        // The client still discards the token; the short server session expires normally.
      }
      _accessToken = null;
      throw const ApiClientException(
        0,
        'secure_storage_unavailable',
        'Secure token storage is unavailable on this device.',
      );
    }
    return ApiUser.fromJson(user);
  }

  @override
  Future<void> logout() async {
    try {
      if (_accessToken != null) {
        await _request('POST', '/api/v1/auth/logout', authenticated: true);
      }
    } finally {
      _accessToken = null;
      await _tokenVault.clear();
    }
  }

  @override
  Future<ApiUser> me() async => ApiUser.fromJson(
    await _request('GET', '/api/v1/auth/me', authenticated: true),
  );

  @override
  Future<ServiceHealth> health() async =>
      ServiceHealth.fromJson(await _request('GET', '/api/v1/health'));

  @override
  Future<FrameInference> detectFrame({
    required List<int> imageBytes,
    required String contentType,
    required String frameId,
    required String deviceId,
    required String sessionId,
    required String eventId,
    required int sequence,
    required DateTime capturedAt,
    int? width,
    int? height,
  }) async {
    if (imageBytes.isEmpty || imageBytes.length > 4 * 1024 * 1024) {
      throw const ApiClientException(
        413,
        'invalid_frame_size',
        'The image must be between 1 byte and 4 MiB.',
      );
    }
    if (contentType != 'image/jpeg' && contentType != 'image/png') {
      throw const ApiClientException(
        415,
        'unsupported_media_type',
        'Submit a JPEG or PNG image.',
      );
    }
    final query = <String, String>{
      'frame_id': frameId,
      'device_id': deviceId,
      'session_id': sessionId,
      'event_id': eventId,
      'sequence': '$sequence',
      'captured_at': capturedAt.toUtc().toIso8601String(),
      if (width != null) 'width': '$width',
      if (height != null) 'height': '$height',
    };
    return FrameInference.fromJson(
      await _request(
        'POST',
        '/api/v1/detections',
        query: query,
        authenticated: true,
        rawBody: imageBytes,
        contentType: contentType,
      ),
    );
  }

  @override
  Future<GoalSettings> goals() async => GoalSettings.fromJson(
    await _request('GET', '/api/v1/goals', authenticated: true),
  );

  @override
  Future<GoalSettings> updateGoals(GoalUpdate values) async =>
      GoalSettings.fromJson(
        await _request(
          'PUT',
          '/api/v1/goals',
          body: values.toJson(),
          authenticated: true,
        ),
      );

  @override
  Future<DailySummary> dailySummary({DateTime? localDay, String? timezone}) {
    final query = <String, String>{};
    if (localDay != null) {
      query['local_day'] =
          '${localDay.year.toString().padLeft(4, '0')}-${localDay.month.toString().padLeft(2, '0')}-${localDay.day.toString().padLeft(2, '0')}';
    }
    if (timezone != null) query['timezone'] = timezone;
    return _request(
      'GET',
      '/api/v1/diary/daily',
      query: query,
      authenticated: true,
    ).then(DailySummary.fromJson);
  }

  @override
  Future<List<DeviceState>> devices() async => _requestList(
    'GET',
    '/api/v1/devices',
    authenticated: true,
  ).then((items) => items.map(DeviceState.fromJson).toList(growable: false));

  @override
  Future<void> registerDevice(String deviceId) async {
    await _request(
      'POST',
      '/api/v1/devices',
      body: {'device_id': deviceId},
      authenticated: true,
    );
  }

  @override
  Future<List<FoodCatalogItem>> catalog({
    String query = '',
    int limit = 50,
  }) async =>
      _requestList(
        'GET',
        '/api/v1/catalog',
        query: {'query': query, 'limit': '$limit'},
        authenticated: true,
      ).then(
        (items) => items.map(FoodCatalogItem.fromJson).toList(growable: false),
      );

  @override
  Future<MealSessionSnapshot?> currentSession() async {
    final result = await _request(
      'GET',
      '/api/v1/sessions/current',
      authenticated: true,
    );
    return result.isEmpty ? null : MealSessionSnapshot.fromJson(result);
  }

  @override
  Future<List<SavedMeal>> history({int limit = 50, int offset = 0}) async =>
      _requestList(
        'GET',
        '/api/v1/diary',
        query: {'limit': '$limit', 'offset': '$offset'},
        authenticated: true,
      ).then((items) => items.map(SavedMeal.fromJson).toList(growable: false));

  @override
  Future<SavedMeal> meal(String mealId) async => SavedMeal.fromJson(
    await _request(
      'GET',
      '/api/v1/meals/${Uri.encodeComponent(mealId)}',
      authenticated: true,
    ),
  );

  @override
  Future<List<MealEvent>> events(
    String sessionId, {
    int afterRevision = 0,
  }) async => _requestList(
    'GET',
    '/api/v1/sessions/${Uri.encodeComponent(sessionId)}/events',
    query: {'after_revision': '$afterRevision'},
    authenticated: true,
  ).then((items) => items.map(MealEvent.fromJson).toList(growable: false));

  @override
  Future<MealSessionSnapshot> startSession(SessionStartCommand values) async =>
      MealSessionSnapshot.fromJson(
        await _request(
          'POST',
          '/api/v1/sessions',
          body: values.toJson(),
          authenticated: true,
        ),
      );

  @override
  Future<MealSessionSnapshot> acknowledgeTare(
    String sessionId,
    TareCommand values,
  ) async => MealSessionSnapshot.fromJson(
    await _request(
      'POST',
      '/api/v1/sessions/${Uri.encodeComponent(sessionId)}/tare',
      body: values.toJson(),
      authenticated: true,
    ),
  );

  @override
  Future<MealSessionSnapshot> submitObservation(
    String sessionId,
    MealObservationCommand values,
  ) async => MealSessionSnapshot.fromJson(
    await _request(
      'POST',
      '/api/v1/sessions/${Uri.encodeComponent(sessionId)}/observations',
      body: values.toJson(),
      authenticated: true,
    ),
  );

  @override
  Future<MealSessionSnapshot> resolveEvent(
    String sessionId,
    String eventId,
    EventResolutionCommand values,
  ) async => MealSessionSnapshot.fromJson(
    await _request(
      'POST',
      '/api/v1/sessions/${Uri.encodeComponent(sessionId)}/events/${Uri.encodeComponent(eventId)}/resolution',
      body: values.toJson(),
      authenticated: true,
    ),
  );

  @override
  Future<SavedMeal> saveMeal(String sessionId, MealSaveCommand values) async =>
      SavedMeal.fromJson(
        await _request(
          'POST',
          '/api/v1/sessions/${Uri.encodeComponent(sessionId)}/save',
          body: values.toJson(),
          authenticated: true,
        ),
      );

  @override
  Future<SavedMeal> editMeal(String mealId, MealEditCommand values) async =>
      SavedMeal.fromJson(
        await _request(
          'PATCH',
          '/api/v1/meals/${Uri.encodeComponent(mealId)}',
          body: values.toJson(),
          authenticated: true,
        ),
      );

  @override
  Future<SavedMeal> deleteMeal(String mealId, MealDeleteCommand values) async =>
      SavedMeal.fromJson(
        await _request(
          'DELETE',
          '/api/v1/meals/${Uri.encodeComponent(mealId)}',
          body: values.toJson(),
          authenticated: true,
        ),
      );

  @override
  Stream<SessionUpdate> watchSession(
    String sessionId, {
    int maximumReconnects = 5,
  }) async* {
    var reconnects = 0;
    var lastRevision = -1;
    final path = '/api/v1/ws/sessions/${Uri.encodeComponent(sessionId)}';
    while (reconnects <= maximumReconnects) {
      final token = _accessToken;
      if (token == null) {
        throw const ApiClientException(
          401,
          'unauthorized',
          'Sign in to watch this session.',
        );
      }
      WebSocket? socket;
      try {
        final httpUri = _uri(path);
        final uri = httpUri.replace(
          scheme: httpUri.scheme == 'https' ? 'wss' : 'ws',
        );
        socket = await WebSocket.connect(
          uri.toString(),
          headers: {'Authorization': 'Bearer $token'},
        );
        await for (final message in socket) {
          final decoded = jsonDecode(message as String);
          if (decoded is! Map<String, dynamic>) continue;
          final update = SessionUpdate.fromJson(decoded);
          final revision = update.revision;
          if (update.type == 'event' && revision <= lastRevision) continue;
          if ((update.type == 'snapshot' || update.type == 'weight') &&
              revision < lastRevision) {
            continue;
          }
          lastRevision = revision;
          reconnects = 0;
          yield update;
        }
      } catch (_) {
        // Retry below; credentials and response bodies are never logged.
      } finally {
        await socket?.close(WebSocketStatus.normalClosure);
      }
      reconnects += 1;
      if (reconnects <= maximumReconnects) {
        final delay = math.min(5000, 250 * (1 << math.min(reconnects - 1, 4)));
        await Future<void>.delayed(Duration(milliseconds: delay));
      }
    }
    throw const ApiClientException(
      503,
      'connection_lost',
      'The live session could not be reconnected.',
    );
  }

  Future<List<Map<String, dynamic>>> _requestList(
    String method,
    String path, {
    Map<String, Object?>? body,
    Map<String, String>? query,
    bool authenticated = false,
  }) async {
    final result = await _request(
      method,
      path,
      body: body,
      query: query,
      authenticated: authenticated,
    );
    final items = result['_list'];
    if (items is! List) {
      throw const ApiClientException(
        502,
        'invalid_response',
        'The service returned an invalid list response.',
      );
    }
    return items
        .whereType<Map>()
        .map((item) => Map<String, dynamic>.from(item))
        .toList(growable: false);
  }

  Future<Map<String, dynamic>> _request(
    String method,
    String path, {
    Map<String, Object?>? body,
    Map<String, String>? query,
    bool authenticated = false,
    String? bearerOverride,
    List<int>? rawBody,
    String? contentType,
  }) async {
    if (body != null && rawBody != null) {
      throw const ApiClientException(
        0,
        'invalid_request_body',
        'A request cannot contain both JSON and binary data.',
      );
    }
    final uri = _uri(path, query);
    final request = await _http.openUrl(method, uri).timeout(_requestTimeout);
    request.followRedirects = false;
    request.headers.set(HttpHeaders.acceptHeader, 'application/json');
    if (body != null) request.headers.contentType = ContentType.json;
    if (rawBody != null) {
      request.headers.set(
        HttpHeaders.contentTypeHeader,
        contentType ?? 'application/octet-stream',
      );
    }
    final token = bearerOverride ?? (authenticated ? _accessToken : null);
    if (authenticated && token == null) {
      throw const ApiClientException(
        401,
        'unauthorized',
        'Sign in to continue.',
      );
    }
    if (token != null)
      request.headers.set(HttpHeaders.authorizationHeader, 'Bearer $token');
    if (body != null) request.add(utf8.encode(jsonEncode(body)));
    if (rawBody != null) request.add(rawBody);
    final response = await request.close().timeout(_requestTimeout);
    final bytes = <int>[];
    await for (final chunk in response.timeout(_requestTimeout)) {
      if (bytes.length + chunk.length > _maximumResponseBytes) {
        throw const ApiClientException(
          502,
          'response_too_large',
          'The service response exceeded the size limit.',
        );
      }
      bytes.addAll(chunk);
    }
    if (response.statusCode == HttpStatus.noContent) return <String, dynamic>{};
    Object? decoded;
    if (bytes.isNotEmpty) {
      try {
        decoded = jsonDecode(utf8.decode(bytes));
      } on FormatException {
        throw const ApiClientException(
          502,
          'invalid_response',
          'The service returned an unreadable response.',
        );
      }
    }
    if (response.statusCode < 200 || response.statusCode >= 300) {
      final map = decoded is Map<String, dynamic>
          ? decoded
          : const <String, dynamic>{};
      if (response.statusCode == HttpStatus.unauthorized &&
          authenticated &&
          bearerOverride == null) {
        _accessToken = null;
        await _tokenVault.clear();
      }
      throw ApiClientException(
        response.statusCode,
        map['code'] is String ? map['code'] as String : 'request_failed',
        map['message'] is String
            ? map['message'] as String
            : 'The service could not complete the request.',
      );
    }
    if (decoded is List) return <String, dynamic>{'_list': decoded};
    if (decoded is Map<String, dynamic>) return decoded;
    if (decoded == null) return <String, dynamic>{};
    throw const ApiClientException(
      502,
      'invalid_response',
      'The service returned an unexpected response.',
    );
  }

  void close() => _http.close(force: true);
}
