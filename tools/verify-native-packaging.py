"""Verify native ELF load alignment and APK permissions without installing release."""
import argparse, struct, zipfile, subprocess, pathlib, os, shutil
import xml.etree.ElementTree as ET
from release_version import read_version
root = pathlib.Path(__file__).resolve().parent.parent
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--apk", type=pathlib.Path, default=root / "app/build/outputs/apk/release/app-release-unsigned.apk")
parser.add_argument("--play", action="store_true", help="Expect the separate Google Play application ID")
parser.add_argument("--direct-updates", action="store_true", help="Expect opt-in GitHub updater permissions/provider")
parser.add_argument("--card-scanner", action="store_true", help="Expect the optional API 26/64-bit offline scanner")
parser.add_argument("--expected-certificate", help="Expected signed APK certificate SHA-256 (hex)")
args = parser.parse_args()
if args.play and args.direct_updates:
    parser.error("The Google Play APK must not include direct updates")
expected_package = "app.kura.wallet.play" if args.play else "app.kura.wallet"
apk = args.apk

sdk_home = os.environ.get("ANDROID_HOME") or os.environ.get("ANDROID_SDK_ROOT")
if not sdk_home:
    sdk_home = str(pathlib.Path(os.environ["LOCALAPPDATA"]) / "Android/sdk")
sdk = pathlib.Path(sdk_home) / "build-tools/36.0.0"
exe = ".exe" if os.name == "nt" else ""
subprocess.run([str(sdk / ("zipalign" + exe)), "-c", "-P", "16", "4", str(apk)], check=True)
badging = subprocess.check_output([str(sdk / ("aapt2" + exe)), "dump", "badging", str(apk)], text=True)
for permission in ("INTERNET", "ACCESS_NETWORK_STATE", "REQUEST_INSTALL_PACKAGES"):
    assert ("android.permission." + permission in badging) == args.direct_updates, permission
assert f"package: name='{expected_package}'" in badging, expected_package
print("Release ID and update permissions match the selected distribution")
assert ("minSdkVersion:'26'" in badging) == (args.play or args.direct_updates or args.card_scanner)
with zipfile.ZipFile(apk) as archive:
    models = ["assets/card-ocr/eng.traineddata", "assets/card-ocr/jpn.traineddata"]
    assert all((name in archive.namelist()) == args.card_scanner for name in models)
    if args.card_scanner:
        import hashlib
        for name, expected in zip(models, ["7d4322bd2a7749724879683fc3912cb542f19906c83bcc1a52132556427170b2", "1f5de9236d2e85f5fdf4b3c500f2d4926f8d9449f28f5394472d9e8d83b91b4d"]):
            assert hashlib.sha256(archive.read(name)).hexdigest() == expected
        abis = {n.split("/")[1] for n in archive.namelist() if n.startswith("lib/") and n.endswith(".so")}
        assert abis == {"arm64-v8a", "x86_64"}, abis
# Inspect the manifest packaged in the supplied APK, including library components.
# A checkout's generated manifest may belong to another build or distribution.
analyzer_name = "apkanalyzer.bat" if os.name == "nt" else "apkanalyzer"
analyzer = pathlib.Path(shutil.which(analyzer_name) or pathlib.Path(sdk_home) / "cmdline-tools/latest/bin" / analyzer_name)
if not analyzer.is_file():
    parser.error("APK manifest verification requires Android SDK Command-Line Tools: apkanalyzer on PATH or in cmdline-tools/latest/bin")
manifest_xml = subprocess.check_output([str(analyzer), "manifest", "print", str(apk)], text=True)
manifest = ET.fromstring(manifest_xml)
a = "{http://schemas.android.com/apk/res/android}"
version = manifest.get(a + "versionName")
expected_version = read_version()
if version != expected_version:
    raise ValueError(f"Expected APK version {expected_version}, got {version}")
print(f"APK release version {version} verified")
providers = manifest.findall("application/provider")
if args.play:
    authorities = {p.get(a + "authorities") for p in providers}
    assert {f"{expected_package}.files", f"{expected_package}.attachments"} <= authorities, authorities
    assert all(authority and authority.startswith(f"{expected_package}.") for authority in authorities), authorities
update_providers = [p for p in providers if (
    p.get(a + "authorities", "").endswith(".android-updates")
    or p.get(a + "name", "").endswith("UpdateFileProvider")
)]
assert len(update_providers) == int(args.direct_updates)
if args.direct_updates:
    assert update_providers[0].get(a + "name") == "io.github.phillip9933.appupdater.UpdateFileProvider"
    assert update_providers[0].get(a + "authorities") == f"{expected_package}.android-updates"
application = manifest.find("application")
assert application is not None
assert application.get(a + "allowBackup") == "false"
assert application.get(a + "debuggable", "false") == "false"
assert application.get(a + "usesCleartextTraffic") == "false"
for component in application:
    if component.tag not in ("activity", "activity-alias", "provider", "service", "receiver"):
        continue
    if component.tag == "provider":
        assert component.get(a + "exported") == "false"
    if component.get(a + "exported") == "true":
        name = component.get(a + "name")
        allowed = {"app.kura.nativeapp.MainActivity": None,
                   "androidx.profileinstaller.ProfileInstallReceiver": "android.permission.DUMP"}
        if args.direct_updates:
            allowed.update({
                "androidx.work.impl.background.systemjob.SystemJobService": "android.permission.BIND_JOB_SERVICE",
                "androidx.work.impl.diagnostics.DiagnosticsReceiver": "android.permission.DUMP",
            })
        assert name in allowed, name
        assert component.get(a + "permission") == allowed[name], name
print("Release backup/debugging disabled; exported components restricted")
with zipfile.ZipFile(apk) as archive:
    if (root / "app/src/main/baseline-prof.txt").is_file():
        for profile in ("assets/dexopt/baseline.prof", "assets/dexopt/baseline.profm"):
            assert archive.getinfo(profile).file_size > 0
            print(profile, archive.getinfo(profile).file_size, "bytes")
    for name in archive.namelist():
        if not name.endswith(".so"):
            continue
        data = archive.read(name)
        assert data[:4] == b"\x7fELF"
        endian = "<" if data[5] == 1 else ">"
        wide = data[4] == 2
        offset = struct.unpack_from(endian + ("Q" if wide else "I"), data, 32 if wide else 28)[0]
        size, count = struct.unpack_from(endian + "HH", data, 54 if wide else 42)
        alignments = []
        for i in range(count):
            pos = offset + i * size
            if struct.unpack_from(endian + "I", data, pos)[0] == 1:
                alignment = struct.unpack_from(endian + ("Q" if wide else "I"), data, pos + (48 if wide else 28))[0]
                assert alignment >= 16384, (name, alignment)
                alignments.append(alignment)
        print(name, "PT_LOAD", alignments)
    if not args.expected_certificate:
        assert not any(n.startswith("META-INF/") and n.endswith((".RSA", ".DSA", ".EC")) for n in archive.namelist())
if args.expected_certificate:
    signer = sdk / ("apksigner.bat" if os.name == "nt" else "apksigner")
    result = subprocess.check_output([str(signer), "verify", "--verbose", "--print-certs", str(apk)], text=True)
    expected = args.expected_certificate.lower().replace(":", "")
    assert len(expected) == 64 and all(c in "0123456789abcdef" for c in expected)
    fingerprints = [line.split(":", 1)[1].strip().lower() for line in result.splitlines()
                    if "certificate SHA-256 digest:" in line and line.startswith("Signer #")]
    assert fingerprints == [expected], "Release signing certificate mismatch"
    print("APK signature verified; certificate matches expected release identity")
else:
    print("Release has no JAR signature (unsigned verification mode)")
print("Native libraries are 16 KiB compatible")
