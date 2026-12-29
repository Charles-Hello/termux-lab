# Termux Lab source export

Independent Android app: io.github.local.termux
Version: 0.118.0-lab.1
Upstream: https://github.com/termux/termux-app
Upstream revision: 8629e632fcb95da272221be327db653fb24befe9

This archive includes the current working-tree modifications and local tooling.
See tools/local/BUILD.txt for the existing build and device provisioning notes.
Keep LICENSE.md and upstream attribution when publishing or redistributing.

Features: original two rows of extra keys and left drawer, added keyboard/new-session
controls, draggable session selector, independent package and data directory.

Build outputs, APKs, caches, local.properties, personal login state, and the local
release-signing key are excluded. app/testkey_untrusted.jks is the upstream public
test keystore, not the device-local release-signing key.

Local build scripts expect a prepared Android/Termux ARM64 environment. The SDK,
Gradle distribution and native build outputs under build/ are not included.
This export was checked for file completeness; no fresh APK build was performed.

Provisioning scripts are optional device-local utilities, not part of APK startup.
Some copy local account configuration; review their documented scope before use.
