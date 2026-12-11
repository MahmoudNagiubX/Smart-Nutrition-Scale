import 'package:flutter/material.dart';

import 'design_tokens.dart';

class SnInsetNavigationBar extends StatelessWidget {
  const SnInsetNavigationBar({
    required this.selectedIndex,
    required this.onDestinationSelected,
    required this.destinations,
    super.key,
  });

  final int selectedIndex;
  final ValueChanged<int> onDestinationSelected;
  final List<NavigationDestination> destinations;

  @override
  Widget build(BuildContext context) => SafeArea(
    top: false,
    child: Padding(
      padding: const EdgeInsets.fromLTRB(SnSpace.page, SnSpace.sm, SnSpace.page, SnSpace.md),
      child: Container(
        decoration: BoxDecoration(
          color: SnColors.canvas,
          borderRadius: BorderRadius.circular(SnRadius.pill),
          border: Border.all(color: SnColors.border),
          boxShadow: [
            BoxShadow(
              color: SnColors.ink.withValues(alpha: 0.06),
              blurRadius: 18,
              offset: const Offset(0, 6),
            ),
          ],
        ),
        clipBehavior: Clip.antiAlias,
        child: NavigationBar(
          selectedIndex: selectedIndex,
          onDestinationSelected: onDestinationSelected,
          destinations: destinations,
        ),
      ),
    ),
  );
}
