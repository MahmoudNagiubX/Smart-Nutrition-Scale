import 'dart:async';
import 'dart:math';

import 'package:flutter/material.dart';

import 'api_client.dart';
import 'api_models.dart';

class ScaleModelPreview extends StatelessWidget {
  const ScaleModelPreview({required this.size, super.key});

  final double size;

  @override
  Widget build(BuildContext context) => SizedBox(
    height: size,
    width: double.infinity,
    child: Center(
      child: Image.asset(
        'assets/scale/scale_model_preview.png',
        width: size,
        height: size,
        fit: BoxFit.contain,
        semanticLabel: '3D preview of the SmartNutri scale assembly',
      ),
    ),
  );
}

class SmartNutriLanding extends StatefulWidget {
  const SmartNutriLanding({
    required this.api,
    required this.buildFixturePreview,
    this.defaultEndpoint = '',
    super.key,
  });

  final SmartNutriApi api;
  final Widget Function(VoidCallback onExit) buildFixturePreview;
  final String defaultEndpoint;

  @override
  State<SmartNutriLanding> createState() => _SmartNutriLandingState();
}

enum _LandingPage { welcome, signIn, createAccount }

class _SmartNutriLandingState extends State<SmartNutriLanding> {
  late final TextEditingController _endpointController;
  final GlobalKey<FormState> _signInFormKey = GlobalKey<FormState>();
  final GlobalKey<FormState> _createAccountFormKey = GlobalKey<FormState>();
  final TextEditingController _displayNameController = TextEditingController();
  final TextEditingController _emailController = TextEditingController();
  final TextEditingController _passwordController = TextEditingController();
  final TextEditingController _confirmationController = TextEditingController();
  ApiUser? _user;
  _LandingPage _page = _LandingPage.welcome;
  bool _fixturePreview = false;
  bool _busy = false;
  bool _showPassword = false;
  bool _showConfirmation = false;
  String? _message;
  bool _isError = false;

  @override
  void initState() {
    super.initState();
    _endpointController = TextEditingController(text: widget.defaultEndpoint);
    if (widget.defaultEndpoint.isNotEmpty) _restore();
  }

  Future<void> _restore() async {
    try {
      await widget.api.configureEndpoint(widget.defaultEndpoint);
      final user = await widget.api.restoreSession();
      if (mounted && user != null) setState(() => _user = user);
    } on ApiClientException {
      // A configured but offline service remains on the sign-in screen.
    } catch (_) {
      // Secure storage may be unavailable on this device; do not expose plugin details.
    }
  }

  Future<bool> _configure() async {
    try {
      await widget.api.configureEndpoint(_endpointController.text);
      return true;
    } on ApiClientException catch (error) {
      _show(error.message, error: true);
      return false;
    }
  }

  Future<void> _signIn() async {
    if (_busy || !(_signInFormKey.currentState?.validate() ?? false)) return;
    if (!await _configure()) return;
    setState(() {
      _busy = true;
      _message = null;
    });
    try {
      final user = await widget.api.login(
        _emailController.text.trim(),
        _passwordController.text,
      );
      if (!mounted) return;
      _passwordController.clear();
      setState(() {
        _user = user;
        _isError = false;
        _message = null;
      });
    } on ApiClientException catch (error) {
      _show(error.message, error: true);
    } catch (_) {
      _show(
        'The service connection failed. Check the address and try again.',
        error: true,
      );
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _register() async {
    if (_busy || !(_createAccountFormKey.currentState?.validate() ?? false)) {
      return;
    }
    if (!await _configure()) return;
    setState(() {
      _busy = true;
      _message = null;
    });
    try {
      final response = await widget.api.register(
        _emailController.text.trim(),
        _passwordController.text,
        displayName: _displayNameController.text.trim(),
      );
      if (!mounted) return;
      _passwordController.clear();
      _confirmationController.clear();
      _show(response.message);
      if (mounted) setState(() => _page = _LandingPage.signIn);
    } on ApiClientException catch (error) {
      _show(error.message, error: true);
    } catch (_) {
      _show(
        'The service connection failed. Check the address and try again.',
        error: true,
      );
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  void _show(String message, {bool error = false}) {
    if (!mounted) return;
    setState(() {
      _message = message;
      _isError = error;
    });
  }

  Future<void> _openConnectionSettings() async {
    var testing = false;
    String? status;
    var failed = false;
    await showDialog<void>(
      context: context,
      builder: (dialogContext) => StatefulBuilder(
        builder: (dialogContext, setDialogState) => AlertDialog(
          title: const Text('Connect to your local service'),
          content: SizedBox(
            width: 420,
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                TextField(
                  key: const ValueKey('service-endpoint'),
                  controller: _endpointController,
                  keyboardType: TextInputType.url,
                  autocorrect: false,
                  decoration: const InputDecoration(
                    labelText: 'Service URL',
                    hintText: 'https://your-local-service:8000',
                  ),
                ),
                const SizedBox(height: 10),
                Text(
                  'Use HTTPS outside an explicitly enabled loopback debug test.',
                  style: Theme.of(dialogContext).textTheme.bodySmall,
                ),
                if (status != null) ...[
                  const SizedBox(height: 12),
                  _InlineMessage(message: status!, isError: failed),
                ],
              ],
            ),
          ),
          actions: [
            TextButton(
              onPressed: testing
                  ? null
                  : () => Navigator.of(dialogContext).pop(),
              child: const Text('Close'),
            ),
            FilledButton.icon(
              key: const ValueKey('test-service-connection'),
              onPressed: testing
                  ? null
                  : () async {
                      setDialogState(() {
                        testing = true;
                        status = null;
                      });
                      try {
                        await widget.api.configureEndpoint(
                          _endpointController.text,
                        );
                        final health = await widget.api.health();
                        final mode = health.mode == 'fixture'
                            ? 'isolated fixture service'
                            : 'local service';
                        setDialogState(() {
                          status =
                              'Connected to the $mode. API: ${health.api}; camera: ${health.camera}; scale: ${health.scale}; detector: ${health.detector}.';
                          failed = false;
                        });
                      } on ApiClientException catch (error) {
                        setDialogState(() {
                          status = error.message;
                          failed = true;
                        });
                      } catch (_) {
                        setDialogState(() {
                          status = 'The service did not respond. Check the address and try again.';
                          failed = true;
                        });
                      } finally {
                        setDialogState(() => testing = false);
                      }
                    },
              icon: testing
                  ? const SizedBox(
                      width: 18,
                      height: 18,
                      child: CircularProgressIndicator(strokeWidth: 2),
                    )
                  : const Icon(Icons.link_rounded),
              label: Text(testing ? 'Testing…' : 'Test connection'),
            ),
          ],
        ),
      ),
    );
  }

  Future<void> _logout() async {
    var failed = false;
    try {
      await widget.api.logout();
    } catch (_) {
      failed = true;
    }
    if (!mounted) return;
    setState(() {
      _user = null;
      _page = _LandingPage.welcome;
      _message = failed
          ? 'This device signed out. The service could not confirm token revocation while offline.'
          : 'Signed out of the local service.';
      _isError = failed;
    });
  }

  @override
  void dispose() {
    _endpointController.dispose();
    _displayNameController.dispose();
    _emailController.dispose();
    _passwordController.dispose();
    _confirmationController.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    if (_fixturePreview) {
      return widget.buildFixturePreview(
        () => setState(() => _fixturePreview = false),
      );
    }
    final user = _user;
    if (user != null) {
      return ConnectedSmartNutriShell(
        api: widget.api,
        user: user,
        onLogout: _logout,
      );
    }
    return switch (_page) {
      _LandingPage.welcome => _buildWelcome(),
      _LandingPage.signIn => _buildSignIn(),
      _LandingPage.createAccount => _buildCreateAccount(),
    };
  }

  Widget _buildWelcome() => Scaffold(
    body: SafeArea(
      child: Center(
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 520),
          child: ListView(
            padding: const EdgeInsets.fromLTRB(24, 36, 24, 32),
            children: [
              const _BrandMark(),
              const SizedBox(height: 30),
              Text(
                'Your plate, understood.',
                style: Theme.of(context).textTheme.displaySmall,
              ),
              const SizedBox(height: 12),
              Text(
                'Track food with measured additions and nutrition estimates from your local SmartNutri service.',
                style: Theme.of(context).textTheme.bodyLarge,
              ),
              const SizedBox(height: 24),
              _Panel(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const ScaleModelPreview(size: 260),
                    const SizedBox(height: 8),
                    Text(
                      'Measured mass. Estimated nutrition.',
                      style: Theme.of(context).textTheme.titleLarge,
                    ),
                    const SizedBox(height: 4),
                    Text(
                      'Your local service keeps account and meal data on your laptop.',
                      style: Theme.of(context).textTheme.bodyMedium,
                    ),
                  ],
                ),
              ),
              const SizedBox(height: 20),
              FilledButton(
                key: const ValueKey('welcome-get-started'),
                onPressed: () => setState(() {
                  _page = _LandingPage.createAccount;
                  _message = null;
                }),
                child: const Text('Get started'),
              ),
              const SizedBox(height: 8),
              OutlinedButton(
                key: const ValueKey('welcome-sign-in'),
                onPressed: () => setState(() {
                  _page = _LandingPage.signIn;
                  _message = null;
                }),
                child: const Text('Sign in'),
              ),
              TextButton.icon(
                key: const ValueKey('welcome-connection-settings'),
                onPressed: _openConnectionSettings,
                icon: const Icon(Icons.settings_ethernet_rounded),
                label: const Text('Connection settings'),
              ),
              if (_message != null) ...[
                const SizedBox(height: 10),
                _InlineMessage(message: _message!, isError: _isError),
              ],
              const SizedBox(height: 14),
              OutlinedButton.icon(
                key: const ValueKey('open-fixture-preview'),
                onPressed: _busy
                    ? null
                    : () => setState(() => _fixturePreview = true),
                icon: const Icon(Icons.science_outlined),
                label: const Text('Open isolated fixture preview'),
              ),
            ],
          ),
        ),
      ),
    ),
  );

  Widget _buildSignIn() => _accountPage(
    title: 'Welcome back.',
    description: 'Sign in to the account stored by your local service.',
    children: [
      Form(
        key: _signInFormKey,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            TextFormField(
              key: const ValueKey('account-email'),
              controller: _emailController,
              keyboardType: TextInputType.emailAddress,
              textInputAction: TextInputAction.next,
              autocorrect: false,
              decoration: const InputDecoration(labelText: 'Email'),
              validator: _emailError,
            ),
            const SizedBox(height: 12),
            TextFormField(
              key: const ValueKey('account-password'),
              controller: _passwordController,
              obscureText: !_showPassword,
              textInputAction: TextInputAction.done,
              decoration: InputDecoration(
                labelText: 'Password',
                suffixIcon: IconButton(
                  key: const ValueKey('toggle-password-visibility'),
                  tooltip: _showPassword ? 'Hide password' : 'Show password',
                  onPressed: () =>
                      setState(() => _showPassword = !_showPassword),
                  icon: Icon(
                    _showPassword ? Icons.visibility_off : Icons.visibility,
                  ),
                ),
              ),
              validator: (value) => value == null || value.isEmpty
                  ? 'Enter your password.'
                  : null,
              onFieldSubmitted: (_) => _signIn(),
            ),
            const SizedBox(height: 16),
            FilledButton(
              key: const ValueKey('sign-in'),
              onPressed: _busy ? null : _signIn,
              child: Text(_busy ? 'Connecting…' : 'Sign in'),
            ),
          ],
        ),
      ),
      TextButton(
        key: const ValueKey('connection-settings'),
        onPressed: _openConnectionSettings,
        child: const Text('Connection settings'),
      ),
      TextButton(
        key: const ValueKey('create-account'),
        onPressed: () => setState(() {
          _page = _LandingPage.createAccount;
          _message = null;
        }),
        child: const Text('New to SmartNutri? Create account'),
      ),
    ],
  );

  Widget _buildCreateAccount() => _accountPage(
    title: 'Create your account',
    description: 'Your account and meal history stay on your local service.',
    children: [
      Form(
        key: _createAccountFormKey,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            TextFormField(
              key: const ValueKey('account-display-name'),
              controller: _displayNameController,
              textCapitalization: TextCapitalization.words,
              textInputAction: TextInputAction.next,
              decoration: const InputDecoration(labelText: 'Display name'),
              validator: (value) {
                final name = value?.trim() ?? '';
                if (name.isEmpty || name.length > 60) {
                  return 'Enter a name using 1 to 60 characters.';
                }
                return null;
              },
            ),
            const SizedBox(height: 10),
            TextFormField(
              key: const ValueKey('account-email'),
              controller: _emailController,
              keyboardType: TextInputType.emailAddress,
              textInputAction: TextInputAction.next,
              autocorrect: false,
              decoration: const InputDecoration(labelText: 'Email'),
              validator: _emailError,
            ),
            const SizedBox(height: 10),
            TextFormField(
              key: const ValueKey('account-password'),
              controller: _passwordController,
              obscureText: !_showPassword,
              textInputAction: TextInputAction.next,
              decoration: InputDecoration(
                labelText: 'Password',
                helperText: 'Use at least 12 characters.',
                suffixIcon: IconButton(
                  key: const ValueKey('toggle-password-visibility'),
                  tooltip: _showPassword ? 'Hide password' : 'Show password',
                  onPressed: () =>
                      setState(() => _showPassword = !_showPassword),
                  icon: Icon(
                    _showPassword ? Icons.visibility_off : Icons.visibility,
                  ),
                ),
              ),
              validator: (value) => value == null || value.length < 12
                  ? 'Use at least 12 characters.'
                  : null,
            ),
            const SizedBox(height: 10),
            TextFormField(
              key: const ValueKey('account-password-confirm'),
              controller: _confirmationController,
              obscureText: !_showConfirmation,
              textInputAction: TextInputAction.done,
              decoration: InputDecoration(
                labelText: 'Confirm password',
                suffixIcon: IconButton(
                  key: const ValueKey('toggle-confirm-password-visibility'),
                  tooltip: _showConfirmation
                      ? 'Hide confirmation'
                      : 'Show confirmation',
                  onPressed: () =>
                      setState(() => _showConfirmation = !_showConfirmation),
                  icon: Icon(
                    _showConfirmation ? Icons.visibility_off : Icons.visibility,
                  ),
                ),
              ),
              validator: (value) => value != _passwordController.text
                  ? 'Passwords do not match.'
                  : null,
              onFieldSubmitted: (_) => _register(),
            ),
            const SizedBox(height: 16),
            FilledButton(
              key: const ValueKey('create-account-submit'),
              onPressed: _busy ? null : _register,
              child: Text(_busy ? 'Creating account…' : 'Create account'),
            ),
          ],
        ),
      ),
      TextButton(
        key: const ValueKey('connection-settings'),
        onPressed: _openConnectionSettings,
        child: const Text('Connection settings'),
      ),
      TextButton(
        key: const ValueKey('create-account-sign-in'),
        onPressed: () => setState(() {
          _page = _LandingPage.signIn;
          _message = null;
        }),
        child: const Text('Already have an account? Sign in'),
      ),
    ],
  );

  Widget _accountPage({
    required String title,
    required String description,
    required List<Widget> children,
  }) => Scaffold(
    body: SafeArea(
      child: Center(
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 520),
          child: ListView(
            padding: const EdgeInsets.fromLTRB(24, 24, 24, 32),
            children: [
              TextButton.icon(
                key: const ValueKey('back-to-welcome'),
                onPressed: () => setState(() {
                  _page = _LandingPage.welcome;
                  _message = null;
                }),
                icon: const Icon(Icons.arrow_back_rounded),
                label: const Text('Back'),
                style: TextButton.styleFrom(alignment: Alignment.centerLeft),
              ),
              const SizedBox(height: 8),
              const _BrandMark(),
              const SizedBox(height: 22),
              Text(title, style: Theme.of(context).textTheme.headlineSmall),
              const SizedBox(height: 8),
              Text(description, style: Theme.of(context).textTheme.bodyMedium),
              const SizedBox(height: 18),
              _Panel(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: children,
                ),
              ),
              if (_message != null) ...[
                const SizedBox(height: 12),
                _InlineMessage(message: _message!, isError: _isError),
              ],
            ],
          ),
        ),
      ),
    ),
  );

  String? _emailError(String? value) {
    final email = value?.trim() ?? '';
    if (!RegExp(r'^[^\s@]+@[^\s@]+$').hasMatch(email)) {
      return 'Enter a valid email address.';
    }
    return null;
  }
}

class ConnectedSmartNutriShell extends StatefulWidget {
  const ConnectedSmartNutriShell({
    required this.api,
    required this.user,
    required this.onLogout,
    super.key,
  });

  final SmartNutriApi api;
  final ApiUser user;
  final Future<void> Function() onLogout;

  @override
  State<ConnectedSmartNutriShell> createState() =>
      _ConnectedSmartNutriShellState();
}

class _ConnectedSmartNutriShellState extends State<ConnectedSmartNutriShell> {
  int _selectedTab = 0;
  int _reloadKey = 0;

  void _refresh() => setState(() => _reloadKey++);

  @override
  Widget build(BuildContext context) {
    final pages = <Widget>[
      ConnectedTodayScreen(api: widget.api, reloadKey: _reloadKey),
      ConnectedScanScreen(api: widget.api, onSaved: _refresh),
      ConnectedDiaryScreen(api: widget.api, reloadKey: _reloadKey),
      ConnectedProfileScreen(
        api: widget.api,
        user: widget.user,
        onLogout: widget.onLogout,
        onUpdated: _refresh,
      ),
    ];
    return Scaffold(
      body: SafeArea(child: pages[_selectedTab]),
      bottomNavigationBar: NavigationBar(
        selectedIndex: _selectedTab,
        onDestinationSelected: (index) => setState(() => _selectedTab = index),
        destinations: const [
          NavigationDestination(
            key: ValueKey('connected-today-tab'),
            icon: Icon(Icons.today_outlined),
            selectedIcon: Icon(Icons.today),
            label: 'Today',
          ),
          NavigationDestination(
            key: ValueKey('connected-scan-tab'),
            icon: Icon(Icons.center_focus_weak_rounded),
            selectedIcon: Icon(Icons.center_focus_strong_rounded),
            label: 'Scan',
          ),
          NavigationDestination(
            key: ValueKey('connected-diary-tab'),
            icon: Icon(Icons.menu_book_outlined),
            selectedIcon: Icon(Icons.menu_book_rounded),
            label: 'Diary',
          ),
          NavigationDestination(
            key: ValueKey('connected-profile-tab'),
            icon: Icon(Icons.person_outline_rounded),
            selectedIcon: Icon(Icons.person_rounded),
            label: 'Profile',
          ),
        ],
      ),
    );
  }
}

class ConnectedTodayScreen extends StatelessWidget {
  const ConnectedTodayScreen({
    required this.api,
    required this.reloadKey,
    super.key,
  });

  final SmartNutriApi api;
  final int reloadKey;

  @override
  Widget build(BuildContext context) {
    return ListView(
      key: ValueKey('connected-today-$reloadKey'),
      padding: const EdgeInsets.fromLTRB(22, 26, 22, 28),
      children: [
        const _PageTitle(
          eyebrow: 'TODAY · LIVE ACCOUNT',
          title: 'A clear picture.',
          description: 'Totals come from saved meals on your local service.',
        ),
        const SizedBox(height: 18),
        _ReloadFutureBuilder<(DailySummary, GoalSettings)>(
          load: () async => (await api.dailySummary(), await api.goals()),
          builder: (context, snapshot, retry) {
            if (snapshot.hasError) return _LoadError(onRetry: retry);
            if (!snapshot.hasData)
              return const _LoadingPanel(label: 'Loading today’s saved meals…');
            final (daily, goals) = snapshot.data!;
            final energy = daily.energyKcal;
            final target = goals.energyKcal;
            return Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                _Panel(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      const _DataLabel(label: 'ENERGY RECORDED'),
                      const SizedBox(height: 7),
                      Text(
                        energy == null
                            ? 'Unknown'
                            : '${_displayNumber(energy)} kcal',
                        style: Theme.of(context).textTheme.headlineSmall,
                      ),
                      const SizedBox(height: 4),
                      Text(
                        target == null
                            ? 'No personal energy goal set'
                            : 'Personal goal: ${_displayNumber(target)} kcal',
                        style: Theme.of(context).textTheme.bodyMedium,
                      ),
                    ],
                  ),
                ),
                const SizedBox(height: 12),
                Row(
                  children: [
                    Expanded(
                      child: _MetricCard(
                        label: 'SAVED MEALS',
                        value: '${daily.mealCount}',
                      ),
                    ),
                    const SizedBox(width: 12),
                    Expanded(
                      child: _MetricCard(
                        label: 'MEASURED MASS',
                        value: '${_displayNumber(daily.netMassG)} g',
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 12),
                _InlineMessage(
                  message: daily.nutritionComplete
                      ? 'Nutrition values are complete for the saved items returned today.'
                      : 'Some nutrition values are unknown. Missing values remain unknown in the total.',
                  isError: false,
                ),
              ],
            );
          },
        ),
      ],
    );
  }
}

class ConnectedScanScreen extends StatefulWidget {
  const ConnectedScanScreen({
    required this.api,
    required this.onSaved,
    super.key,
  });

  final SmartNutriApi api;
  final VoidCallback onSaved;

  @override
  State<ConnectedScanScreen> createState() => _ConnectedScanScreenState();
}

class _ConnectedScanScreenState extends State<ConnectedScanScreen> {
  bool _saving = false;
  bool _liveConnected = false;
  String? _liveError;
  String? _watchingSessionId;
  int _lastRevision = -1;
  String? _savedSessionId;
  MealSessionSnapshot? _liveSession;
  final Map<String, MealEvent> _liveEvents = {};
  StreamSubscription<SessionUpdate>? _sessionSubscription;
  String? _pendingSaveSessionId;
  MealSaveCommand? _pendingSaveCommand;

  @override
  void didUpdateWidget(covariant ConnectedScanScreen oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.api != widget.api) {
      unawaited(_sessionSubscription?.cancel());
      _sessionSubscription = null;
      _watchingSessionId = null;
      _liveSession = null;
      _liveEvents.clear();
      _savedSessionId = null;
      _pendingSaveSessionId = null;
      _pendingSaveCommand = null;
    }
  }

  @override
  void dispose() {
    unawaited(_sessionSubscription?.cancel());
    super.dispose();
  }

  void _watchSession(String sessionId, int initialRevision) {
    if (_watchingSessionId == sessionId) return;
    unawaited(_sessionSubscription?.cancel());
    _watchingSessionId = sessionId;
    _lastRevision = initialRevision;
    _liveSession = null;
    _liveEvents.clear();
    _liveConnected = false;
    _liveError = null;
    _savedSessionId = null;
    _pendingSaveSessionId = null;
    _pendingSaveCommand = null;
    try {
      _sessionSubscription = widget.api
          .watchSession(sessionId)
          .listen(
            (update) => _applySessionUpdate(sessionId, update),
            onError: (Object _) {
              if (!mounted || _watchingSessionId != sessionId) return;
              setState(() {
                _liveConnected = false;
                _liveError = 'Live updates are unavailable. The session snapshot remains readable.';
              });
            },
          );
    } catch (_) {
      _liveError = 'Live updates are unavailable. The session snapshot remains readable.';
    }
  }

  void _applySessionUpdate(String sessionId, SessionUpdate update) {
    if (!mounted || _watchingSessionId != sessionId) return;
    final snapshot = update.snapshot;
    if (snapshot != null) {
      if (snapshot.sessionId != sessionId || update.revision < _lastRevision) {
        return;
      }
      setState(() {
        _lastRevision = update.revision;
        _liveSession = snapshot;
        _liveConnected = true;
        _liveError = null;
      });
      return;
    }
    final event = update.event;
    if (event == null || update.revision <= _lastRevision) return;
    setState(() {
      _lastRevision = update.revision;
      _liveEvents[event.eventId] = event;
      _liveConnected = true;
      _liveError = null;
    });
    unawaited(_refreshSnapshotAfterEvent(sessionId, update.revision));
  }

  Future<void> _refreshSnapshotAfterEvent(
    String sessionId,
    int eventRevision,
  ) async {
    try {
      final snapshot = await widget.api.currentSession();
      if (!mounted ||
          _watchingSessionId != sessionId ||
          snapshot == null ||
          snapshot.sessionId != sessionId ||
          snapshot.revision < eventRevision ||
          snapshot.revision < _lastRevision) {
        return;
      }
      setState(() => _liveSession = snapshot);
    } catch (_) {
      if (!mounted || _watchingSessionId != sessionId) return;
      setState(() {
        _liveError = 'A live event arrived, but the latest session state could not be refreshed.';
      });
    }
  }

  MealSaveCommand _saveCommandFor(
    MealSessionSnapshot session,
    String timezoneName,
  ) {
    if (_pendingSaveSessionId == session.sessionId &&
        _pendingSaveCommand != null) {
      return _pendingSaveCommand!;
    }
    final suffix =
        '${DateTime.now().microsecondsSinceEpoch}-${Random.secure().nextInt(1 << 20)}';
    final command = MealSaveCommand(
      saveId: 'save-$suffix',
      idempotencyKey: 'save-key-$suffix',
      expectedRevision: session.revision,
      savedAt: DateTime.now().toUtc(),
      timezoneName: timezoneName,
    );
    _pendingSaveSessionId = session.sessionId;
    _pendingSaveCommand = command;
    return command;
  }

  Future<void> _save(MealSessionSnapshot session) async {
    if (_saving) return;
    setState(() => _saving = true);
    try {
      final goals = await widget.api.goals();
      await widget.api.saveMeal(
        session.sessionId,
        _saveCommandFor(session, goals.timezoneName),
      );
      _pendingSaveSessionId = null;
      _pendingSaveCommand = null;
      if (mounted) setState(() => _savedSessionId = session.sessionId);
      widget.onSaved();
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(content: Text('Meal saved by the local service.')),
        );
      }
    } on ApiClientException catch (error) {
      if (mounted) {
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text(error.message)));
      }
    } finally {
      if (mounted) setState(() => _saving = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return ListView(
      padding: const EdgeInsets.fromLTRB(22, 26, 22, 28),
      children: [
        const _PageTitle(
          eyebrow: 'MEAL SESSION · LIVE SERVICE',
          title: 'Add to your plate.',
          description: 'Only service-confirmed weight and event state can enter a real meal.',
        ),
        const SizedBox(height: 18),
        _ReloadFutureBuilder<MealSessionSnapshot?>(
          load: widget.api.currentSession,
          builder: (context, snapshot, retry) {
            if (snapshot.hasError) return _LoadError(onRetry: retry);
            if (!snapshot.hasData)
              return const _LoadingPanel(label: 'Checking the active session…');
            final session = snapshot.data;
            if (session == null) {
              return const _InformationPanel(
                icon: Icons.scale_outlined,
                title: 'No active meal session',
                body: 'A registered scale and camera source are not connected. Tare and food-entry controls stay unavailable until the backend receives validated measurements.',
              );
            }
            _watchSession(session.sessionId, session.revision);
            final live = _liveSession;
            final current =
                live != null &&
                    live.sessionId == session.sessionId &&
                    live.revision >= session.revision
                ? live
                : session;
            final status = current.status;
            final tareAcknowledged = current.tareAcknowledged;
            final unresolved = current.unresolvedMassG;
            final net = current.netMassG;
            final canSave =
                tareAcknowledged &&
                net > 0 &&
                unresolved.abs() <= 0.5 &&
                (status == 'ready' || status == 'review_required');
            return Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                _Panel(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      const _DataLabel(label: 'SERVICE SESSION'),
                      const SizedBox(height: 8),
                      Text(
                        status.replaceAll('_', ' '),
                        style: Theme.of(context).textTheme.titleLarge,
                      ),
                      const SizedBox(height: 8),
                      Text(
                        'Revision ${current.revision} · ${_displayNumber(net)} g',
                        style: Theme.of(context).textTheme.bodyMedium,
                      ),
                      Text(
                        '${_displayNumber(unresolved)} g unresolved',
                        style: Theme.of(context).textTheme.bodyMedium,
                      ),
                      _StateLine(
                        label: 'Live updates',
                        state: _liveError != null
                            ? 'unavailable'
                            : _liveConnected
                            ? 'connected'
                            : 'connecting',
                      ),
                      if (_liveError != null) ...[
                        const SizedBox(height: 4),
                        Text(
                          _liveError!,
                          style: Theme.of(context).textTheme.bodyMedium,
                        ),
                      ],
                    ],
                  ),
                ),
                const SizedBox(height: 12),
                if (_savedSessionId == current.sessionId)
                  const _InformationPanel(
                    icon: Icons.check_circle_outline_rounded,
                    title: 'Meal saved',
                    body: 'The local service confirmed this meal was saved.',
                  )
                else if (status == 'awaiting_tare')
                  const _InformationPanel(
                    icon: Icons.pan_tool_alt_outlined,
                    title: 'Waiting for a verified tare',
                    body: 'The service has no validated live scale source. This app will not send a guessed zero or create a tare from a button press.',
                  )
                else if (canSave)
                  FilledButton.icon(
                    key: const ValueKey('save-live-meal'),
                    onPressed: _saving ? null : () => _save(current),
                    icon: const Icon(Icons.bookmark_add_outlined),
                    label: Text(_saving ? 'Saving…' : 'Save verified meal'),
                  )
                else
                  const _InlineMessage(
                    message: 'The current revision still needs a valid review or has unresolved mass. The service will decide whether saving is allowed.',
                    isError: false,
                  ),
                const SizedBox(height: 12),
                _ReloadFutureBuilder<List<MealEvent>>(
                  load: () => widget.api.events(session.sessionId),
                  builder: (context, events, retry) {
                    if (events.hasError) return _LoadError(onRetry: retry);
                    if (!events.hasData) {
                      if (events.connectionState != ConnectionState.done) {
                        return const _LoadingPanel(
                          label: 'Loading meal events…',
                        );
                      }
                      if (_liveEvents.isEmpty) {
                        return const _InformationPanel(
                          icon: Icons.event_note_outlined,
                          title: 'No confirmed food events yet',
                          body: 'This session has no saved detection and weight events to review.',
                        );
                      }
                    }
                    final byId = <String, MealEvent>{
                      for (final event in events.data ?? <MealEvent>[])
                        event.eventId: event,
                      ..._liveEvents,
                    };
                    if (byId.isEmpty) {
                      return const _InformationPanel(
                        icon: Icons.event_note_outlined,
                        title: 'No confirmed food events yet',
                        body: 'This session has no saved detection and weight events to review.',
                      );
                    }
                    final displayedEvents = byId.values.toList()
                      ..sort(
                        (left, right) =>
                            left.revision.compareTo(right.revision),
                      );
                    return _Panel(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                            'Recent service events',
                            style: Theme.of(context).textTheme.titleLarge,
                          ),
                          const SizedBox(height: 8),
                          ...displayedEvents.map(
                            (event) => ListTile(
                              contentPadding: EdgeInsets.zero,
                              title: Text(event.foodId ?? 'Unresolved event'),
                              subtitle: Text(
                                '${event.kind} · ${event.status} · revision ${event.revision}',
                              ),
                              trailing: Text(
                                '${_displayNumber(event.deltaMassG)} g',
                              ),
                            ),
                          ),
                        ],
                      ),
                    );
                  },
                ),
              ],
            );
          },
        ),
      ],
    );
  }
}

class ConnectedDiaryScreen extends StatelessWidget {
  const ConnectedDiaryScreen({
    required this.api,
    required this.reloadKey,
    super.key,
  });

  final SmartNutriApi api;
  final int reloadKey;

  @override
  Widget build(BuildContext context) {
    return ListView(
      key: ValueKey('connected-diary-$reloadKey'),
      padding: const EdgeInsets.fromLTRB(22, 26, 22, 28),
      children: [
        const _PageTitle(
          eyebrow: 'SAVED MEALS',
          title: 'Your diary.',
          description: 'Only meals persisted by your account are listed here.',
        ),
        const SizedBox(height: 18),
        _ReloadFutureBuilder<List<SavedMeal>>(
          load: () => api.history(),
          builder: (context, snapshot, retry) {
            if (snapshot.hasError) return _LoadError(onRetry: retry);
            if (!snapshot.hasData)
              return const _LoadingPanel(label: 'Loading your diary…');
            if (snapshot.data!.isEmpty) {
              return const _InformationPanel(
                icon: Icons.menu_book_outlined,
                title: 'No saved meals yet',
                body: 'When a verified session is saved by the service, its measured mass and available nutrition appear here.',
              );
            }
            return Column(
              children: snapshot.data!
                  .map((meal) => _MealHistoryCard(api: api, meal: meal))
                  .toList(),
            );
          },
        ),
      ],
    );
  }
}

class _MealHistoryCard extends StatelessWidget {
  const _MealHistoryCard({required this.api, required this.meal});

  final SmartNutriApi api;
  final SavedMeal meal;

  Future<void> _openDetails(BuildContext context) async {
    try {
      final detail = await api.meal(meal.mealId);
      if (!context.mounted) return;
      await showDialog<void>(
        context: context,
        builder: (context) => _SavedMealDetailDialog(meal: detail),
      );
    } on ApiClientException catch (error) {
      if (context.mounted) {
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text(error.message)));
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final ingredients = meal.ingredients;
    return Padding(
      padding: const EdgeInsets.only(bottom: 12),
      child: _Panel(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Expanded(
                  child: Text(
                    '${_displayNumber(meal.netMassG)} g meal',
                    style: Theme.of(context).textTheme.titleLarge,
                  ),
                ),
                _Pill(label: meal.nutritionComplete ? 'COMPLETE' : 'PARTIAL'),
              ],
            ),
            const SizedBox(height: 7),
            Text(
              ingredients.isEmpty
                  ? 'Ingredient details unavailable'
                  : ingredients.keys.join(' · '),
              style: Theme.of(context).textTheme.bodyMedium,
            ),
            const SizedBox(height: 12),
            Align(
              alignment: Alignment.centerLeft,
              child: TextButton.icon(
                key: ValueKey('meal-detail-${meal.mealId}'),
                onPressed: () => _openDetails(context),
                icon: const Icon(Icons.receipt_long_outlined),
                label: const Text('View saved details'),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _SavedMealDetailDialog extends StatelessWidget {
  const _SavedMealDetailDialog({required this.meal});

  final SavedMeal meal;

  @override
  Widget build(BuildContext context) {
    final nutrients = meal.nutrientTotals.entries.toList()
      ..sort((left, right) => left.key.compareTo(right.key));
    final ingredients = meal.ingredients.values.toList()
      ..sort((left, right) => left.foodId.compareTo(right.foodId));
    return AlertDialog(
      title: const Text('Saved meal details'),
      content: SizedBox(
        width: 440,
        child: SingleChildScrollView(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              const _DataLabel(label: 'SCALE MEASUREMENT'),
              const SizedBox(height: 5),
              Text('${_displayNumber(meal.netMassG)} g total'),
              if (meal.unresolvedMassG > 0) ...[
                const SizedBox(height: 3),
                Text(
                  '${_displayNumber(meal.unresolvedMassG)} g remains unassigned',
                  style: Theme.of(context).textTheme.bodyMedium,
                ),
              ],
              const SizedBox(height: 16),
              const _DataLabel(label: 'NUTRITION ESTIMATE'),
              const SizedBox(height: 5),
              Text(
                meal.nutritionComplete
                    ? 'Estimated from saved reference records.'
                    : 'Nutrition estimate incomplete',
                style: Theme.of(context).textTheme.titleMedium,
              ),
              if (meal.nutritionComplete) ...[
                const SizedBox(height: 7),
                ...nutrients.map(
                  (entry) => Padding(
                    padding: const EdgeInsets.only(bottom: 3),
                    child: Text(
                      '${_nutrientLabel(entry.key)}: ${entry.value == null ? '—' : '${_displayNumber(entry.value!)} ${_nutrientUnit(entry.key)}'}',
                    ),
                  ),
                ),
              ] else ...[
                const SizedBox(height: 5),
                Text(
                  'One or more nutrition values are unavailable. A complete meal total is not shown.',
                  style: Theme.of(context).textTheme.bodyMedium,
                ),
              ],
              const SizedBox(height: 16),
              const _DataLabel(label: 'FOOD ATTRIBUTION & SOURCES'),
              const SizedBox(height: 6),
              if (ingredients.isEmpty)
                Text(
                  'Ingredient details are unavailable.',
                  style: Theme.of(context).textTheme.bodyMedium,
                )
              else
                ...ingredients.map(
                  (ingredient) => Padding(
                    padding: const EdgeInsets.only(bottom: 10),
                    child: DecoratedBox(
                      decoration: BoxDecoration(
                        color: const Color(0xFFF6F5F5),
                        borderRadius: BorderRadius.circular(14),
                      ),
                      child: Padding(
                        padding: const EdgeInsets.all(12),
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(
                              ingredient.foodId,
                              style: Theme.of(context).textTheme.titleMedium,
                            ),
                            const SizedBox(height: 3),
                            Text(
                              'Attributed ${_displayNumber(ingredient.massG)} g',
                              style: Theme.of(context).textTheme.bodyMedium,
                            ),
                            const SizedBox(height: 5),
                            Text(
                              'Source: ${ingredient.source ?? 'Unavailable'}',
                              style: Theme.of(context).textTheme.bodyMedium,
                            ),
                            Text(
                              'Record: ${ingredient.sourceRecordId ?? 'Unavailable'}',
                              style: Theme.of(context).textTheme.bodyMedium,
                            ),
                            if (ingredient.nutritionVersion != null)
                              Text(
                                'Nutrition version: ${ingredient.nutritionVersion}',
                                style: Theme.of(context).textTheme.bodyMedium,
                              ),
                            const SizedBox(height: 5),
                            Text(
                              _ingredientNutrients(ingredient),
                              style: Theme.of(context).textTheme.bodyMedium,
                            ),
                          ],
                        ),
                      ),
                    ),
                  ),
                ),
              const SizedBox(height: 6),
              Text(
                'Total mass comes from the scale session. Food-level grams are attributed through the recorded session events; nutrition values are reference estimates.',
                style: Theme.of(context).textTheme.bodySmall,
              ),
            ],
          ),
        ),
      ),
      actions: [
        TextButton(
          key: const ValueKey('meal-detail-close'),
          onPressed: () => Navigator.pop(context),
          child: const Text('Close'),
        ),
      ],
    );
  }

  String _ingredientNutrients(MealIngredient ingredient) {
    final entries =
        ingredient.nutrientsTotal.entries
            .where((entry) => entry.value != null)
            .toList()
          ..sort((left, right) => left.key.compareTo(right.key));
    if (entries.isEmpty) return 'Nutrition values unavailable.';
    return entries
        .map(
          (entry) =>
              '${_nutrientLabel(entry.key)} ${_displayNumber(entry.value!)} ${_nutrientUnit(entry.key)}',
        )
        .join(' · ');
  }
}

String _nutrientLabel(String key) => key
    .split('_')
    .map(
      (part) =>
          part.isEmpty ? part : '${part[0].toUpperCase()}${part.substring(1)}',
    )
    .join(' ');

String _nutrientUnit(String key) => key == 'energy_kcal'
    ? 'kcal'
    : key.endsWith('_mg')
    ? 'mg'
    : 'g';

class ConnectedProfileScreen extends StatelessWidget {
  const ConnectedProfileScreen({
    required this.api,
    required this.user,
    required this.onLogout,
    required this.onUpdated,
    super.key,
  });

  final SmartNutriApi api;
  final ApiUser user;
  final Future<void> Function() onLogout;
  final VoidCallback onUpdated;

  @override
  Widget build(BuildContext context) {
    return ListView(
      padding: const EdgeInsets.fromLTRB(22, 26, 22, 28),
      children: [
        const _PageTitle(
          eyebrow: 'ACCOUNT & DEVICES',
          title: 'Your system.',
          description: 'Connection states are reported by the local service.',
        ),
        const SizedBox(height: 18),
        _Panel(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              const _DataLabel(label: 'SIGNED IN'),
              const SizedBox(height: 6),
              if (user.displayName != null && user.displayName!.isNotEmpty) ...[
                Text(
                  user.displayName!,
                  style: Theme.of(context).textTheme.titleLarge,
                ),
                const SizedBox(height: 2),
              ],
              Text(
                user.email,
                style: user.displayName == null
                    ? Theme.of(context).textTheme.titleLarge
                    : Theme.of(context).textTheme.bodyMedium,
              ),
            ],
          ),
        ),
        const SizedBox(height: 12),
        _ReloadFutureBuilder<List<Object>>(
          load: () =>
              Future.wait<Object>([api.health(), api.devices(), api.goals()]),
          builder: (context, snapshot, retry) {
            if (snapshot.hasError) return _LoadError(onRetry: retry);
            if (!snapshot.hasData)
              return const _LoadingPanel(label: 'Checking local devices…');
            final health = snapshot.data![0] as ServiceHealth;
            final devices = snapshot.data![1] as List<DeviceState>;
            final goals = snapshot.data![2] as GoalSettings;
            return Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                _Panel(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      const ScaleModelPreview(size: 190),
                      const SizedBox(height: 8),
                      Text(
                        'Local hardware',
                        style: Theme.of(context).textTheme.titleLarge,
                      ),
                      const SizedBox(height: 12),
                      _StateLine(label: 'API', state: health.api),
                      _StateLine(label: 'Camera', state: health.camera),
                      _StateLine(label: 'Scale', state: health.scale),
                      _StateLine(label: 'Model', state: health.detector),
                      const SizedBox(height: 8),
                      Text(
                        devices.isEmpty
                            ? 'No device is registered to this account.'
                            : devices
                                  .map(
                                    (item) => '${item.deviceId}: ${item.state}',
                                  )
                                  .join('\n'),
                        style: Theme.of(context).textTheme.bodyMedium,
                      ),
                    ],
                  ),
                ),
                const SizedBox(height: 12),
                _GoalsForm(api: api, goals: goals, onUpdated: onUpdated),
              ],
            );
          },
        ),
        const SizedBox(height: 12),
        OutlinedButton.icon(
          key: const ValueKey('connected-logout'),
          onPressed: onLogout,
          icon: const Icon(Icons.logout_rounded),
          label: const Text('Sign out'),
        ),
      ],
    );
  }
}

class _GoalsForm extends StatefulWidget {
  const _GoalsForm({
    required this.api,
    required this.goals,
    required this.onUpdated,
  });

  final SmartNutriApi api;
  final GoalSettings goals;
  final VoidCallback onUpdated;

  @override
  State<_GoalsForm> createState() => _GoalsFormState();
}

class _GoalsFormState extends State<_GoalsForm> {
  late final TextEditingController _energyController;
  late final TextEditingController _proteinController;
  bool _busy = false;
  String? _message;

  @override
  void initState() {
    super.initState();
    _energyController = TextEditingController(
      text: _goalText(widget.goals.energyKcal),
    );
    _proteinController = TextEditingController(
      text: _goalText(widget.goals.proteinG),
    );
  }

  Future<void> _save() async {
    double? parse(TextEditingController controller) {
      final text = controller.text.trim();
      if (text.isEmpty) return null;
      final value = double.tryParse(text);
      if (value == null || value < 0 || !value.isFinite)
        throw const FormatException();
      return value;
    }

    try {
      final values = GoalUpdate(
        timezoneName: widget.goals.timezoneName,
        energyKcal: parse(_energyController),
        proteinG: parse(_proteinController),
        carbohydrateG: widget.goals.carbohydrateG,
        fatG: widget.goals.fatG,
        fiberG: widget.goals.fiberG,
        sodiumMg: widget.goals.sodiumMg,
      );
      setState(() {
        _busy = true;
        _message = null;
      });
      await widget.api.updateGoals(values);
      widget.onUpdated();
      if (mounted) setState(() => _message = 'Goals saved by the service.');
    } on FormatException {
      setState(
        () => _message = 'Enter a nonnegative number or leave the field empty.',
      );
    } on ApiClientException catch (error) {
      if (mounted) setState(() => _message = error.message);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  void dispose() {
    _energyController.dispose();
    _proteinController.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return _Panel(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Text('Daily targets', style: Theme.of(context).textTheme.titleLarge),
          const SizedBox(height: 4),
          Text(
            'Leave a target empty when you do not want one.',
            style: Theme.of(context).textTheme.bodyMedium,
          ),
          const SizedBox(height: 12),
          TextField(
            key: const ValueKey('goal-energy'),
            controller: _energyController,
            keyboardType: const TextInputType.numberWithOptions(decimal: true),
            decoration: const InputDecoration(labelText: 'Energy · kcal'),
          ),
          const SizedBox(height: 10),
          TextField(
            key: const ValueKey('goal-protein'),
            controller: _proteinController,
            keyboardType: const TextInputType.numberWithOptions(decimal: true),
            decoration: const InputDecoration(labelText: 'Protein · g'),
          ),
          if (_message != null) ...[
            const SizedBox(height: 8),
            Text(_message!, style: Theme.of(context).textTheme.bodyMedium),
          ],
          const SizedBox(height: 12),
          FilledButton(
            key: const ValueKey('save-goals'),
            onPressed: _busy ? null : _save,
            child: Text(_busy ? 'Saving…' : 'Save targets'),
          ),
        ],
      ),
    );
  }
}

class _BrandMark extends StatelessWidget {
  const _BrandMark();

  @override
  Widget build(BuildContext context) {
    return Row(
      children: [
        Container(
          width: 48,
          height: 48,
          decoration: const BoxDecoration(
            color: Color(0xFFF9E9EC),
            shape: BoxShape.circle,
          ),
          child: const Icon(Icons.restaurant_rounded, color: Color(0xFFA80E26)),
        ),
        const SizedBox(width: 12),
        Text(
          'SMARTNUTRI',
          style: Theme.of(context).textTheme.titleMedium
              ?.copyWith(letterSpacing: 1.2),
        ),
      ],
    );
  }
}

class _PageTitle extends StatelessWidget {
  const _PageTitle({
    required this.eyebrow,
    required this.title,
    required this.description,
  });

  final String eyebrow;
  final String title;
  final String description;

  @override
  Widget build(BuildContext context) => Column(
    crossAxisAlignment: CrossAxisAlignment.start,
    children: [
      Text(
        eyebrow,
        style: Theme.of(context).textTheme.labelLarge
            ?.copyWith(color: const Color(0xFFA80E26), letterSpacing: 1),
      ),
      const SizedBox(height: 7),
      Text(title, style: Theme.of(context).textTheme.displaySmall),
      const SizedBox(height: 7),
      Text(description, style: Theme.of(context).textTheme.bodyMedium),
    ],
  );
}

class _Panel extends StatelessWidget {
  const _Panel({required this.child});

  final Widget child;

  @override
  Widget build(BuildContext context) => Container(
    padding: const EdgeInsets.all(18),
    decoration: BoxDecoration(
      color: Colors.white,
      borderRadius: BorderRadius.circular(22),
      border: Border.all(color: const Color(0xFFE8E1DE)),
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
  Widget build(BuildContext context) => _Panel(
    child: Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Icon(icon, color: const Color(0xFFA80E26)),
        const SizedBox(width: 12),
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

class _LoadingPanel extends StatelessWidget {
  const _LoadingPanel({required this.label});

  final String label;

  @override
  Widget build(BuildContext context) => _Panel(
    child: Row(
      children: [
        const SizedBox.square(
          dimension: 20,
          child: CircularProgressIndicator(strokeWidth: 2),
        ),
        const SizedBox(width: 12),
        Expanded(
          child: Text(label, style: Theme.of(context).textTheme.bodyMedium),
        ),
      ],
    ),
  );
}

class _ReloadFutureBuilder<T> extends StatefulWidget {
  const _ReloadFutureBuilder({
    required this.load,
    required this.builder,
    super.key,
  });

  final Future<T> Function() load;
  final Widget Function(
    BuildContext context,
    AsyncSnapshot<T> snapshot,
    VoidCallback retry,
  )
  builder;

  @override
  State<_ReloadFutureBuilder<T>> createState() =>
      _ReloadFutureBuilderState<T>();
}

class _ReloadFutureBuilderState<T> extends State<_ReloadFutureBuilder<T>> {
  late Future<T> _future;

  @override
  void initState() {
    super.initState();
    _future = widget.load();
  }

  @override
  void didUpdateWidget(covariant _ReloadFutureBuilder<T> oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.load != widget.load) _future = widget.load();
  }

  void _retry() => setState(() => _future = widget.load());

  @override
  Widget build(BuildContext context) => FutureBuilder<T>(
    future: _future,
    builder: (context, snapshot) => widget.builder(context, snapshot, _retry),
  );
}

class _LoadError extends StatelessWidget {
  const _LoadError({required this.onRetry});

  final VoidCallback onRetry;

  @override
  Widget build(BuildContext context) => Column(
    crossAxisAlignment: CrossAxisAlignment.stretch,
    children: [
      const _InformationPanel(
        icon: Icons.cloud_off_outlined,
        title: 'Service unavailable',
        body: 'Could not load this account data. Check the local service connection and try again.',
      ),
      const SizedBox(height: 8),
      OutlinedButton(onPressed: onRetry, child: const Text('Retry')),
    ],
  );
}

class _InlineMessage extends StatelessWidget {
  const _InlineMessage({required this.message, required this.isError});

  final String message;
  final bool isError;

  @override
  Widget build(BuildContext context) => Container(
    padding: const EdgeInsets.all(13),
    decoration: BoxDecoration(
      color: isError ? const Color(0xFFFFF0EE) : const Color(0xFFF9E9EC),
      borderRadius: BorderRadius.circular(14),
    ),
    child: Text(
      message,
      style: Theme.of(context).textTheme.bodyMedium?.copyWith(
        color: isError ? const Color(0xFF8B1E18) : const Color(0xFFA80E26),
      ),
    ),
  );
}

class _MetricCard extends StatelessWidget {
  const _MetricCard({required this.label, required this.value});

  final String label;
  final String value;

  @override
  Widget build(BuildContext context) => _Panel(
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        _DataLabel(label: label),
        const SizedBox(height: 7),
        Text(value, style: Theme.of(context).textTheme.titleLarge),
      ],
    ),
  );
}

class _DataLabel extends StatelessWidget {
  const _DataLabel({required this.label});

  final String label;

  @override
  Widget build(BuildContext context) => Text(
    label,
    style: Theme.of(context).textTheme.labelSmall?.copyWith(
      color: const Color(0xFF63636F),
      letterSpacing: 0.8,
      fontWeight: FontWeight.w700,
    ),
  );
}

class _Pill extends StatelessWidget {
  const _Pill({required this.label});

  final String label;

  @override
  Widget build(BuildContext context) => Container(
    padding: const EdgeInsets.symmetric(horizontal: 9, vertical: 6),
    decoration: BoxDecoration(
      color: const Color(0xFFF9E9EC),
      borderRadius: BorderRadius.circular(999),
    ),
    child: Text(
      label,
      style: const TextStyle(
        fontSize: 9,
        fontWeight: FontWeight.w800,
        color: Color(0xFFA80E26),
      ),
    ),
  );
}

class _StateLine extends StatelessWidget {
  const _StateLine({required this.label, required this.state});

  final String label;
  final String state;

  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.symmetric(vertical: 4),
    child: Row(
      children: [
        Expanded(
          child: Text(label, style: Theme.of(context).textTheme.titleMedium),
        ),
        Text(
          state.replaceAll('_', ' '),
          style: Theme.of(context).textTheme.bodyMedium,
        ),
      ],
    ),
  );
}

String _goalText(Object? value) => value == null ? '' : _displayNumber(value);

String _displayNumber(Object? value) {
  final number = _asDouble(value);
  if (number == number.roundToDouble()) return number.toInt().toString();
  return number.toStringAsFixed(1);
}

double _asDouble(Object? value) {
  if (value is num) return value.toDouble();
  if (value is String) return double.tryParse(value) ?? 0;
  return 0;
}
