import 'dart:convert';
import 'dart:io';
import 'dart:ui' as ui;

import 'package:flutter/rendering.dart';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:smartnutri_app/src/food_illustrations.dart';

const List<String> _fixtureCatalogFoodIds = [
  'apple_raw',
  'banana_raw',
  'orange_raw',
  'strawberry_raw',
  'grapes',
  'bread_white',
  'rice_cooked',
  'pasta_cooked',
  'egg_boiled',
  'carrot_raw',
  'cucumber_raw',
  'tomato_raw',
];

void main() {
  testWidgets('paint every active and candidate dataset ID', (tester) async {
    final ids = <String>[];
    for (final name in ['myfoodrepo-v2.1', 'foodseg103-candidate']) {
      final data = jsonDecode(
        File('../../training/configs/taxonomy.$name.json').readAsStringSync(),
      );
      for (final item in data['canonical_classes']) {
        final id = item['food_id'] as String;
        expect(foodIllustrationFor(id)?.foodId, id);
        ids.add(id);
      }
    }
    expect(ids.length, 186);
    final key = GlobalKey();
    await tester.binding.setSurfaceSize(const Size(896, 896));
    addTearDown(() => tester.binding.setSurfaceSize(null));
    await tester.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: RepaintBoundary(
            key: key,
            child: Wrap(
              children: [
                for (final id in ids) SnFoodVector(foodId: id, size: 64),
              ],
            ),
          ),
        ),
      ),
    );
    expect(find.byIcon(Icons.help_outline_rounded), findsNothing);
    if (const bool.fromEnvironment('EXPORT_FOOD_PREVIEW')) {
      final boundary =
          key.currentContext!.findRenderObject()! as RenderRepaintBoundary;
      await tester.runAsync(() async {
        final image = await boundary.toImage();
        final bytes = await image.toByteData(format: ui.ImageByteFormat.png);
        await File('../../outputs/food-vectors.png')
            .writeAsBytes(bytes!.buffer.asUint8List());
        image.dispose();
      });
    }
    expect(tester.takeException(), isNull);
  });

  test('candidate registry maps all 12 fixture catalog IDs and leaves unknown foods neutral', () {
    for (final foodId in _fixtureCatalogFoodIds) {
      final definition = foodIllustrationFor(foodId);
      expect(
        definition,
        isNotNull,
        reason: 'Missing vector illustration mapping for fixture ID: $foodId',
      );
      expect(definition!.illustrationKey, isNotEmpty);
      expect(definition.provenance, contains('candidate illustration only'));
    }

    final apple = foodIllustrationFor('apple_raw');
    expect(apple?.illustrationKey, 'apple');
    expect(apple?.label, 'Apple, raw');
    expect(foodIllustrationFor('unreviewed_food'), isNull);
    expect(foodDisplayName('unreviewed_food'), 'Unreviewed Food');
  });

  testWidgets(
    'all 12 fixture catalog IDs render vector art without neutral fallback',
    (tester) async {
      await tester.pumpWidget(
        MaterialApp(
          home: Scaffold(
            body: SingleChildScrollView(
              child: Wrap(
                children: [
                  for (final foodId in _fixtureCatalogFoodIds)
                    SnFoodVector(
                      key: ValueKey('vector-$foodId'),
                      foodId: foodId,
                    ),
                ],
              ),
            ),
          ),
        ),
      );

      for (final foodId in _fixtureCatalogFoodIds) {
        expect(find.byKey(ValueKey('vector-$foodId')), findsOneWidget);
      }
      expect(find.byIcon(Icons.help_outline_rounded), findsNothing);
    },
  );

  testWidgets('plate shows each aggregated food once and marks unknown IDs', (
    tester,
  ) async {
    await tester.pumpWidget(
      const MaterialApp(
        home: Scaffold(
          body: SnFoodPlate(
            size: 232,
            ingredients: {
              'apple_raw': 150,
              'banana_raw': 80,
              'unreviewed_food': 12,
            },
          ),
        ),
      ),
    );

    expect(find.byKey(const ValueKey('plate-food-apple_raw')), findsOneWidget);
    expect(find.byKey(const ValueKey('plate-food-banana_raw')), findsOneWidget);
    expect(
      find.byKey(const ValueKey('plate-food-unreviewed_food')),
      findsOneWidget,
    );
    expect(find.byIcon(Icons.help_outline_rounded), findsOneWidget);
  });
}
