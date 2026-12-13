typedef JsonMap = Map<String, dynamic>;

String _text(Object? value, String field) {
  if (value is String) return value;
  throw FormatException('Service response is missing $field.');
}

double? _number(Object? value) {
  if (value == null) return null;
  final number = value is num
      ? value.toDouble()
      : value is String
      ? double.tryParse(value)
      : null;
  return number != null && number.isFinite ? number : null;
}

double _requiredNumber(Object? value, String field) {
  final number = _number(value);
  if (number == null) {
    throw FormatException('Service response is missing or has invalid $field.');
  }
  return number;
}

Map<String, double> _requiredNumbers(Object? value, String field) => _object(
  value,
).map((key, item) => MapEntry(key, _requiredNumber(item, '$field.$key')));

Map<String, dynamic> _object(Object? value) {
  if (value is Map) return Map<String, dynamic>.from(value);
  return <String, dynamic>{};
}

int _integer(Object? value, String field) {
  if (value is int) return value;
  throw FormatException('Service response is missing $field.');
}

bool _boolean(Object? value) => value == true;

class RegistrationResult {
  const RegistrationResult({required this.message});

  final String message;

  factory RegistrationResult.fromJson(JsonMap json) =>
      RegistrationResult(message: _text(json['message'], 'message'));
}

class ApiUser {
  const ApiUser({required this.userId, required this.email, this.displayName});

  final String userId;
  final String email;
  final String? displayName;

  factory ApiUser.fromJson(JsonMap json) => ApiUser(
    userId: _text(json['user_id'], 'user_id'),
    email: _text(json['email'], 'email'),
    displayName: json['display_name'] is String
        ? json['display_name'] as String
        : null,
  );
}

class ServiceHealth {
  const ServiceHealth({
    required this.mode,
    required this.api,
    required this.camera,
    required this.scale,
    required this.detector,
  });

  final String mode;
  final String api;
  final String camera;
  final String scale;
  final String detector;

  factory ServiceHealth.fromJson(JsonMap json) => ServiceHealth(
    mode: _text(json['mode'], 'mode'),
    api: _text(json['api'], 'api'),
    camera: _text(json['camera'], 'camera'),
    scale: _text(json['scale'], 'scale'),
    detector: _text(json['detector'], 'detector'),
  );
}

class FoodPrediction {
  const FoodPrediction({
    required this.foodId,
    required this.bboxXyxy,
    required this.score,
    required this.frameId,
    required this.capturedAt,
  });

  final String foodId;
  final List<double> bboxXyxy;
  final double score;
  final String frameId;
  final DateTime capturedAt;

  factory FoodPrediction.fromJson(JsonMap json) {
    final bounds = json['bbox_xyxy'];
    if (bounds is! List ||
        bounds.length != 4 ||
        bounds.any((value) => value is! num)) {
      throw const FormatException('Service returned invalid detection bounds.');
    }
    final score = _number(json['score']);
    if (score == null || score < 0 || score > 1) {
      throw const FormatException(
        'Service returned an invalid detection score.',
      );
    }
    return FoodPrediction(
      foodId: _text(json['canonical_food_id'], 'canonical_food_id'),
      bboxXyxy: bounds
          .map((value) => (value as num).toDouble())
          .toList(growable: false),
      score: score,
      frameId: _text(json['frame_id'], 'frame_id'),
      capturedAt: DateTime.parse(_text(json['captured_at'], 'captured_at')),
    );
  }
}

class FrameInference {
  const FrameInference({
    required this.frameId,
    required this.eventId,
    required this.taxonomyVersion,
    required this.width,
    required this.height,
    required this.preprocessingProfile,
    required this.preprocessingDurationMs,
    required this.inferenceDurationMs,
    required this.resultStatus,
    required this.detections,
  });

  final String frameId;
  final String eventId;
  final String taxonomyVersion;
  final int width;
  final int height;
  final String preprocessingProfile;
  final double preprocessingDurationMs;
  final double inferenceDurationMs;
  final String resultStatus;
  final List<FoodPrediction> detections;

  factory FrameInference.fromJson(JsonMap json) {
    final rows = json['detections'];
    if (rows is! List || rows.any((value) => value is! Map)) {
      throw const FormatException(
        'Service returned an invalid detection list.',
      );
    }
    final preprocessingDuration = _number(json['preprocessing_duration_ms']);
    final inferenceDuration = _number(json['inference_duration_ms']);
    if (preprocessingDuration == null ||
        preprocessingDuration < 0 ||
        inferenceDuration == null ||
        inferenceDuration < 0) {
      throw const FormatException(
        'Service returned invalid inference timings.',
      );
    }
    return FrameInference(
      frameId: _text(json['frame_id'], 'frame_id'),
      eventId: _text(json['event_id'], 'event_id'),
      taxonomyVersion: _text(json['taxonomy_version'], 'taxonomy_version'),
      width: _integer(json['width'], 'width'),
      height: _integer(json['height'], 'height'),
      preprocessingProfile: _text(
        json['preprocessing_profile'],
        'preprocessing_profile',
      ),
      preprocessingDurationMs: preprocessingDuration,
      inferenceDurationMs: inferenceDuration,
      resultStatus: _text(json['result_status'], 'result_status'),
      detections: rows
          .map(
            (value) => FoodPrediction.fromJson(
              Map<String, dynamic>.from(value as Map),
            ),
          )
          .toList(growable: false),
    );
  }
}

class GoalSettings {
  const GoalSettings({
    required this.timezoneName,
    required this.configured,
    this.energyKcal,
    this.proteinG,
    this.carbohydrateG,
    this.fatG,
    this.fiberG,
    this.sodiumMg,
  });

  final String timezoneName;
  final bool configured;
  final double? energyKcal;
  final double? proteinG;
  final double? carbohydrateG;
  final double? fatG;
  final double? fiberG;
  final double? sodiumMg;

  factory GoalSettings.fromJson(JsonMap json) => GoalSettings(
    timezoneName: _text(json['timezone_name'], 'timezone_name'),
    configured: _boolean(json['configured']),
    energyKcal: _number(json['energy_kcal']),
    proteinG: _number(json['protein_g']),
    carbohydrateG: _number(json['carbohydrate_g']),
    fatG: _number(json['fat_g']),
    fiberG: _number(json['fiber_g']),
    sodiumMg: _number(json['sodium_mg']),
  );
}

class GoalUpdate {
  const GoalUpdate({
    required this.timezoneName,
    this.energyKcal,
    this.proteinG,
    this.carbohydrateG,
    this.fatG,
    this.fiberG,
    this.sodiumMg,
  });

  final String timezoneName;
  final double? energyKcal;
  final double? proteinG;
  final double? carbohydrateG;
  final double? fatG;
  final double? fiberG;
  final double? sodiumMg;

  JsonMap toJson() => {
    'timezone_name': timezoneName,
    'energy_kcal': energyKcal,
    'protein_g': proteinG,
    'carbohydrate_g': carbohydrateG,
    'fat_g': fatG,
    'fiber_g': fiberG,
    'sodium_mg': sodiumMg,
  };
}

class DailySummary {
  const DailySummary({
    required this.localDay,
    required this.timezoneName,
    required this.mealCount,
    required this.netMassG,
    required this.nutrientTotals,
    required this.nutrientCoverageG,
    required this.nutritionComplete,
  });

  final String localDay;
  final String timezoneName;
  final int mealCount;
  final double netMassG;
  final Map<String, double?> nutrientTotals;
  final Map<String, double> nutrientCoverageG;
  final bool nutritionComplete;

  double? get energyKcal => nutrientTotals['energy_kcal'];

  factory DailySummary.fromJson(JsonMap json) {
    final totals = _object(json['nutrient_totals']);
    return DailySummary(
      localDay: _text(json['local_day'], 'local_day'),
      timezoneName: _text(json['timezone_name'], 'timezone_name'),
      mealCount: _integer(json['meal_count'], 'meal_count'),
      netMassG: _requiredNumber(json['net_mass_g'], 'net_mass_g'),
      nutrientTotals: totals.map((key, value) => MapEntry(key, _number(value))),
      nutrientCoverageG: _requiredNumbers(
        json['nutrient_coverage_g'],
        'nutrient_coverage_g',
      ),
      nutritionComplete: _boolean(json['nutrition_complete']),
    );
  }
}

class DeviceState {
  const DeviceState({required this.deviceId, required this.state});

  final String deviceId;
  final String state;

  factory DeviceState.fromJson(JsonMap json) => DeviceState(
    deviceId: _text(json['device_id'], 'device_id'),
    state: _text(json['state'], 'state'),
  );
}

class FoodCatalogItem {
  const FoodCatalogItem({
    required this.foodId,
    required this.version,
    required this.source,
    required this.sourceRecordId,
    required this.energyKcalPer100G,
    this.fdcId,
    this.sourceDescription,
    this.preparation,
    this.ediblePortionAssumption,
    this.mappingStatus,
    this.mappingNote,
  });

  final String foodId;
  final String version;
  final String source;
  final String? sourceRecordId;
  final double? energyKcalPer100G;
  final int? fdcId;
  final String? sourceDescription;
  final String? preparation;
  final String? ediblePortionAssumption;
  final String? mappingStatus;
  final String? mappingNote;

  factory FoodCatalogItem.fromJson(JsonMap json) {
    final nutrients = _object(json['nutrients_per_100g']);
    return FoodCatalogItem(
      foodId: _text(json['food_id'], 'food_id'),
      version: _text(json['nutrition_version'], 'nutrition_version'),
      source: _text(json['source'], 'source'),
      sourceRecordId: json['source_record_id'] as String?,
      energyKcalPer100G: _number(nutrients['energy_kcal']),
      fdcId: json['fdc_id'] is int ? json['fdc_id'] as int : null,
      sourceDescription: json['source_description'] as String?,
      preparation: json['preparation'] as String?,
      ediblePortionAssumption: json['edible_portion_assumption'] as String?,
      mappingStatus: json['mapping_status'] as String?,
      mappingNote: json['mapping_note'] as String?,
    );
  }
}

class MealSessionSnapshot {
  const MealSessionSnapshot({
    required this.sessionId,
    required this.userId,
    required this.deviceId,
    required this.status,
    required this.revision,
    required this.tareAcknowledged,
    required this.netMassG,
    required this.unresolvedMassG,
    required this.attributedMassG,
    this.ingredients = const {},
    this.nutrientTotals = const {},
    this.nutrientCoverageG = const {},
    this.nutritionComplete = false,
    this.latestWeightSequence = 0,
  });

  final String sessionId;
  final String userId;
  final String deviceId;
  final String status;
  final int revision;
  final bool tareAcknowledged;
  final double netMassG;
  final double unresolvedMassG;
  final Map<String, double> attributedMassG;
  final Map<String, MealIngredient> ingredients;
  final Map<String, double?> nutrientTotals;
  final Map<String, double> nutrientCoverageG;
  final bool nutritionComplete;
  final int latestWeightSequence;

  factory MealSessionSnapshot.fromJson(JsonMap json) {
    Map<String, double?> nutrientValues(Object? value) =>
        _object(value).map((key, item) => MapEntry(key, _number(item)));
    return MealSessionSnapshot(
      sessionId: _text(json['session_id'], 'session_id'),
      userId: _text(json['user_id'], 'user_id'),
      deviceId: _text(json['device_id'], 'device_id'),
      status: _text(json['status'], 'status'),
      revision: _integer(json['revision'], 'revision'),
      tareAcknowledged: _boolean(json['tare_acknowledged']),
      netMassG: _requiredNumber(json['net_mass_g'], 'net_mass_g'),
      unresolvedMassG: _requiredNumber(
        json['unresolved_mass_g'],
        'unresolved_mass_g',
      ),
      attributedMassG: _requiredNumbers(
        json['attributed_mass_g'],
        'attributed_mass_g',
      ),
      ingredients: _object(json['ingredients']).map(
        (key, value) => MapEntry(key, MealIngredient.fromJson(_object(value))),
      ),
      nutrientTotals: nutrientValues(json['nutrient_totals']),
      nutrientCoverageG: _requiredNumbers(
        json['nutrient_coverage_g'],
        'nutrient_coverage_g',
      ),
      nutritionComplete: _boolean(json['nutrition_complete']),
      latestWeightSequence: json['latest_weight_sequence'] is int
          ? json['latest_weight_sequence'] as int
          : 0,
    );
  }
}

class MealEvent {
  const MealEvent({
    required this.eventId,
    required this.kind,
    required this.status,
    required this.foodId,
    required this.deltaMassG,
    required this.revision,
  });

  final String eventId;
  final String kind;
  final String status;
  final String? foodId;
  final double deltaMassG;
  final int revision;

  factory MealEvent.fromJson(JsonMap json) => MealEvent(
    eventId: _text(json['event_id'], 'event_id'),
    kind: _text(json['kind'], 'kind'),
    status: _text(json['status'], 'status'),
    foodId: json['food_id'] as String?,
    deltaMassG: _requiredNumber(json['delta_mass_g'], 'delta_mass_g'),
    revision: _integer(json['revision'], 'revision'),
  );
}

class MealIngredient {
  const MealIngredient({
    required this.foodId,
    required this.massG,
    required this.nutritionVersion,
    required this.source,
    required this.sourceRecordId,
    required this.nutrientsPer100G,
    required this.nutrientsTotal,
  });

  final String foodId;
  final double massG;
  final String? nutritionVersion;
  final String? source;
  final String? sourceRecordId;
  final Map<String, double?> nutrientsPer100G;
  final Map<String, double?> nutrientsTotal;

  double? get energyKcal => nutrientsTotal['energy_kcal'];

  factory MealIngredient.fromJson(JsonMap json) {
    Map<String, double?> values(Object? value) =>
        _object(value).map((key, item) => MapEntry(key, _number(item)));
    return MealIngredient(
      foodId: _text(json['food_id'], 'food_id'),
      massG: _requiredNumber(json['mass_g'], 'mass_g'),
      nutritionVersion: json['nutrition_version'] as String?,
      source: json['source'] as String?,
      sourceRecordId: json['source_record_id'] as String?,
      nutrientsPer100G: values(json['nutrients_per_100g']),
      nutrientsTotal: values(json['nutrients_total']),
    );
  }
}

class SavedMeal {
  const SavedMeal({
    required this.mealId,
    required this.sessionId,
    required this.revision,
    required this.savedAt,
    required this.timezoneName,
    required this.netMassG,
    required this.unresolvedMassG,
    required this.nutritionComplete,
    required this.ingredients,
    required this.nutrientTotals,
    required this.nutrientCoverageG,
    required this.isDeleted,
  });

  final String mealId;
  final String sessionId;
  final int revision;
  final DateTime? savedAt;
  final String timezoneName;
  final double netMassG;
  final double unresolvedMassG;
  final bool nutritionComplete;
  final Map<String, MealIngredient> ingredients;
  final Map<String, double?> nutrientTotals;
  final Map<String, double> nutrientCoverageG;
  final bool isDeleted;

  double? get energyKcal => nutrientTotals['energy_kcal'];

  factory SavedMeal.fromJson(JsonMap json) {
    final rawIngredients = _object(json['ingredients']);
    Map<String, double?> values(Object? value) =>
        _object(value).map((key, item) => MapEntry(key, _number(item)));
    return SavedMeal(
      mealId: _text(json['meal_id'], 'meal_id'),
      sessionId: _text(json['session_id'], 'session_id'),
      revision: _integer(json['revision'], 'revision'),
      savedAt: json['saved_at'] is String
          ? DateTime.tryParse(json['saved_at'] as String)
          : null,
      timezoneName: _text(json['timezone_name'], 'timezone_name'),
      netMassG: _requiredNumber(json['net_mass_g'], 'net_mass_g'),
      unresolvedMassG: _requiredNumber(
        json['unresolved_mass_g'],
        'unresolved_mass_g',
      ),
      nutritionComplete: _boolean(json['nutrition_complete']),
      ingredients: rawIngredients.map(
        (key, value) => MapEntry(key, MealIngredient.fromJson(_object(value))),
      ),
      nutrientTotals: values(json['nutrient_totals']),
      nutrientCoverageG: _requiredNumbers(
        json['nutrient_coverage_g'],
        'nutrient_coverage_g',
      ),
      isDeleted: _boolean(json['is_deleted']),
    );
  }
}

class LiveScaleWeight {
  const LiveScaleWeight({
    required this.calibratedGrams,
    required this.stabilityState,
    required this.tareStatus,
    required this.bootId,
    required this.sequence,
    required this.hostReceivedAt,
    this.deviceId,
    this.deviceMonotonicMs,
    this.rawCounts,
    this.filteredCounts,
    this.calibrationStatus,
    this.calibrationVersion,
  });

  final double calibratedGrams;
  final String stabilityState;
  final String tareStatus;
  final String bootId;
  final int sequence;
  final DateTime hostReceivedAt;
  final String? deviceId;
  final int? deviceMonotonicMs;
  final int? rawCounts;
  final double? filteredCounts;
  final String? calibrationStatus;
  final String? calibrationVersion;

  factory LiveScaleWeight.fromJson(JsonMap json) {
    final hostReceivedRaw = _text(
      json['host_received_at'],
      'weight.host_received_at',
    );
    final hostReceivedAt = DateTime.tryParse(hostReceivedRaw);
    if (hostReceivedAt == null) {
      throw const FormatException(
        'Service response has invalid weight.host_received_at.',
      );
    }
    return LiveScaleWeight(
      calibratedGrams: _requiredNumber(
        json['calibrated_grams'],
        'weight.calibrated_grams',
      ),
      stabilityState: _text(json['stability_state'], 'weight.stability_state'),
      tareStatus: _text(json['tare_status'], 'weight.tare_status'),
      bootId: _text(json['boot_id'], 'weight.boot_id'),
      sequence: _integer(json['sequence'], 'weight.sequence'),
      hostReceivedAt: hostReceivedAt,
      deviceId: json['device_id'] is String ? json['device_id'] as String : null,
      deviceMonotonicMs: json['device_monotonic_ms'] is int
          ? json['device_monotonic_ms'] as int
          : null,
      rawCounts: json['raw_counts'] is int ? json['raw_counts'] as int : null,
      filteredCounts: _number(json['filtered_counts']),
      calibrationStatus: json['calibration_status'] is String
          ? json['calibration_status'] as String
          : null,
      calibrationVersion: json['calibration_version'] is String
          ? json['calibration_version'] as String
          : null,
    );
  }
}

class LiveWeightUpdate {
  const LiveWeightUpdate({required this.state, this.weight});

  static const validStates = {
    'ready',
    'offline',
    'calibration_required',
    'not_configured',
  };

  final String state;
  final LiveScaleWeight? weight;

  bool get isReady => state == 'ready' && weight != null;

  factory LiveWeightUpdate.fromJson(JsonMap json) {
    final state = _text(json['state'], 'state');
    if (!validStates.contains(state)) {
      throw const FormatException('Unknown live weight state.');
    }
    final rawWeight = json['weight'];
    if (state == 'ready') {
      if (rawWeight is! Map) {
        throw const FormatException('Service response is missing weight.');
      }
      return LiveWeightUpdate(
        state: state,
        weight: LiveScaleWeight.fromJson(Map<String, dynamic>.from(rawWeight)),
      );
    }
    return LiveWeightUpdate(state: state);
  }
}

class SessionUpdate {
  const SessionUpdate({
    required this.type,
    required this.revision,
    this.snapshot,
    this.event,
    this.weight,
  });

  final String type;
  final int revision;
  final MealSessionSnapshot? snapshot;
  final MealEvent? event;
  final LiveWeightUpdate? weight;

  factory SessionUpdate.fromJson(JsonMap json) {
    final type = _text(json['type'], 'type');
    final revision = _integer(json['revision'], 'revision');
    final data = _object(json['data']);
    if (type == 'snapshot') {
      return SessionUpdate(
        type: type,
        revision: revision,
        snapshot: MealSessionSnapshot.fromJson(data),
      );
    }
    if (type == 'event') {
      return SessionUpdate(
        type: type,
        revision: revision,
        event: MealEvent.fromJson(data),
      );
    }
    if (type == 'weight') {
      return SessionUpdate(
        type: type,
        revision: revision,
        weight: LiveWeightUpdate.fromJson(data),
      );
    }
    throw const FormatException('Unknown live session update type.');
  }
}

class SessionStartCommand {
  const SessionStartCommand({
    required this.deviceId,
    required this.sessionId,
    required this.taxonomyVersion,
    required this.idempotencyKey,
    required this.startedAt,
  });

  final String deviceId;
  final String sessionId;
  final String taxonomyVersion;
  final String idempotencyKey;
  final DateTime startedAt;

  JsonMap toJson() => {
    'device_id': deviceId,
    'session_id': sessionId,
    'taxonomy_version': taxonomyVersion,
    'idempotency_key': idempotencyKey,
    'started_at': startedAt.toUtc().toIso8601String(),
  };
}

class WeightReading {
  const WeightReading({
    required this.deviceId,
    required this.bootId,
    required this.sequence,
    required this.deviceMonotonicMs,
    required this.hostReceivedAt,
    required this.rawCounts,
    required this.filteredCounts,
    required this.calibratedGrams,
    required this.stabilityState,
    required this.calibrationStatus,
    required this.calibrationVersion,
    required this.tareStatus,
  });

  final String deviceId;
  final String bootId;
  final int sequence;
  final int deviceMonotonicMs;
  final DateTime hostReceivedAt;
  final int rawCounts;
  final double? filteredCounts;
  final double? calibratedGrams;
  final String stabilityState;
  final String calibrationStatus;
  final String? calibrationVersion;
  final String tareStatus;

  JsonMap toJson() => {
    'schema_version': 1,
    'device_id': deviceId,
    'boot_id': bootId,
    'sequence': sequence,
    'device_monotonic_ms': deviceMonotonicMs,
    'host_received_at': hostReceivedAt.toUtc().toIso8601String(),
    'raw_counts': rawCounts,
    'filtered_counts': filteredCounts,
    'calibrated_grams': calibratedGrams,
    'stability_state': stabilityState,
    'calibration_status': calibrationStatus,
    'calibration_version': calibrationVersion,
    'tare_status': tareStatus,
    'status': 'ok',
    'error': null,
  };
}

class TareCommand {
  const TareCommand({
    required this.eventId,
    required this.idempotencyKey,
    required this.expectedRevision,
    required this.weight,
    required this.emptyPlateVerified,
    required this.tareAcknowledged,
  });

  final String eventId;
  final String idempotencyKey;
  final int expectedRevision;
  final WeightReading weight;
  final bool emptyPlateVerified;
  final bool tareAcknowledged;

  JsonMap toJson() => {
    'event_id': eventId,
    'idempotency_key': idempotencyKey,
    'expected_revision': expectedRevision,
    'weight': weight.toJson(),
    'empty_plate_verified': emptyPlateVerified,
    'tare_acknowledged': tareAcknowledged,
  };
}

class FoodDetection {
  const FoodDetection({
    required this.foodId,
    required this.box,
    required this.score,
    required this.frameId,
    required this.capturedAt,
  });

  final String foodId;
  final List<double> box;
  final double score;
  final String frameId;
  final DateTime capturedAt;

  JsonMap toJson() => {
    'canonical_food_id': foodId,
    'bbox_xyxy': box,
    'score': score,
    'frame_id': frameId,
    'captured_at': capturedAt.toUtc().toIso8601String(),
  };
}

class CameraFrame {
  const CameraFrame({
    required this.cameraId,
    required this.bootId,
    required this.sequence,
    required this.frameId,
    required this.capturedAt,
    required this.width,
    required this.height,
    required this.detections,
    this.qualityStatus = 'accepted',
  });

  final String cameraId;
  final String bootId;
  final int sequence;
  final String frameId;
  final DateTime capturedAt;
  final int width;
  final int height;
  final String qualityStatus;
  final List<FoodDetection> detections;

  JsonMap toJson() => {
    'camera_id': cameraId,
    'boot_id': bootId,
    'sequence': sequence,
    'frame_id': frameId,
    'captured_at': capturedAt.toUtc().toIso8601String(),
    'width': width,
    'height': height,
    'quality_status': qualityStatus,
    'detections': detections.map((item) => item.toJson()).toList(),
  };
}

class MealObservationCommand {
  const MealObservationCommand({
    required this.eventId,
    required this.idempotencyKey,
    required this.deviceId,
    required this.expectedRevision,
    required this.beforeWeight,
    required this.captureWeights,
    required this.afterWeight,
    required this.beforeFrames,
    required this.afterFrames,
  });

  final String eventId;
  final String idempotencyKey;
  final String deviceId;
  final int expectedRevision;
  final WeightReading beforeWeight;
  final List<WeightReading> captureWeights;
  final WeightReading afterWeight;
  final List<CameraFrame> beforeFrames;
  final List<CameraFrame> afterFrames;

  JsonMap toJson() => {
    'event_id': eventId,
    'idempotency_key': idempotencyKey,
    'device_id': deviceId,
    'expected_revision': expectedRevision,
    'before_weight': beforeWeight.toJson(),
    'capture_weights': captureWeights.map((item) => item.toJson()).toList(),
    'after_weight': afterWeight.toJson(),
    'before_frames': beforeFrames.map((item) => item.toJson()).toList(),
    'after_frames': afterFrames.map((item) => item.toJson()).toList(),
  };
}

class EventResolutionCommand {
  const EventResolutionCommand({
    required this.foodId,
    required this.resolutionId,
    required this.idempotencyKey,
    required this.expectedRevision,
    required this.resolvedAt,
    this.assignedMassG,
  });

  final String foodId;
  final String resolutionId;
  final String idempotencyKey;
  final int expectedRevision;
  final DateTime resolvedAt;
  final double? assignedMassG;

  JsonMap toJson() => {
    'food_id': foodId,
    'resolution_id': resolutionId,
    'idempotency_key': idempotencyKey,
    'expected_revision': expectedRevision,
    'resolved_at': resolvedAt.toUtc().toIso8601String(),
    if (assignedMassG != null) 'assigned_mass_g': assignedMassG,
  };
}

class MealSaveCommand {
  const MealSaveCommand({
    required this.saveId,
    required this.idempotencyKey,
    required this.expectedRevision,
    required this.savedAt,
    required this.timezoneName,
  });

  final String saveId;
  final String idempotencyKey;
  final int expectedRevision;
  final DateTime savedAt;
  final String timezoneName;

  JsonMap toJson() => {
    'save_id': saveId,
    'idempotency_key': idempotencyKey,
    'expected_revision': expectedRevision,
    'saved_at': savedAt.toUtc().toIso8601String(),
    'timezone_name': timezoneName,
  };
}

class MealEditCommand {
  const MealEditCommand({
    required this.correctionId,
    required this.idempotencyKey,
    required this.expectedRevision,
    required this.editedAt,
    required this.ingredientsG,
  });

  final String correctionId;
  final String idempotencyKey;
  final int expectedRevision;
  final DateTime editedAt;
  final Map<String, double> ingredientsG;

  JsonMap toJson() => {
    'correction_id': correctionId,
    'idempotency_key': idempotencyKey,
    'expected_revision': expectedRevision,
    'edited_at': editedAt.toUtc().toIso8601String(),
    'ingredients_g': ingredientsG,
  };
}

class MealDeleteCommand {
  const MealDeleteCommand({
    required this.deletionId,
    required this.idempotencyKey,
    required this.expectedRevision,
    required this.deletedAt,
  });

  final String deletionId;
  final String idempotencyKey;
  final int expectedRevision;
  final DateTime deletedAt;

  JsonMap toJson() => {
    'deletion_id': deletionId,
    'idempotency_key': idempotencyKey,
    'expected_revision': expectedRevision,
    'deleted_at': deletedAt.toUtc().toIso8601String(),
  };
}
