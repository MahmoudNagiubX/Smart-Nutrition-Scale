import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:smartnutri_app/src/food_illustrations.dart';

void main() {
  test(
    'candidate registry maps exact IDs and leaves unknown foods neutral',
    () {
      final apple = foodIllustrationFor('apple_raw');
      expect(apple?.illustrationKey, 'apple');
      expect(apple?.label, 'Apple, raw');
      expect(apple?.provenance, contains('candidate illustration only'));
      expect(foodIllustrationFor('unreviewed_food'), isNull);
      expect(foodDisplayName('unreviewed_food'), 'Unreviewed Food');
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
