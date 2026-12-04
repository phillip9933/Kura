import java.util.Properties
import java.io.File
plugins { id("com.android.application"); id("org.jetbrains.kotlin.plugin.compose") }
val cardScanner = providers.gradleProperty("cardScanner").orNull == "true"
val directUpdates = providers.gradleProperty("directUpdates").orNull == "true"
val playDistribution = providers.gradleProperty("playDistribution").orNull == "true"
require(!playDistribution || (cardScanner && !directUpdates)) {
    "playDistribution requires the offline scanner build (cardScanner=true, directUpdates=false)"
}
val releaseConfig = providers.fileContents(rootProject.layout.projectDirectory.file("release.xcconfig")).asText.get()
val versionComponent = "(?:0|[1-9][0-9]*)"
val versionAssignment = Regex("""MARKETING_VERSION[ \t]*=[ \t]*($versionComponent\.$versionComponent\.$versionComponent)""")
val releaseVersion = requireNotNull(versionAssignment.matchEntire(releaseConfig.trim())) {
    "Expected MARKETING_VERSION = x.y.z in release.xcconfig"
}.groupValues[1]
val androidVersionCode = 124
val playVersionCode = providers.gradleProperty("playVersionCode").orNull?.let { value ->
    require(playDistribution) { "playVersionCode requires playDistribution=true" }
    val code = value.toIntOrNull()
    require(value.matches(Regex("[1-9][0-9]{0,9}")) && code != null &&
        code in (androidVersionCode + 1)..2_100_000_000) {
        "playVersionCode must be an integer above $androidVersionCode and at most 2100000000"
    }
    code
}
android { namespace = "app.kura.nativeapp"; compileSdk { version = release(37) { minorApiLevel = 0 } }
 defaultConfig { applicationId = if (playDistribution) "app.kura.wallet.play" else "app.kura.wallet"; minSdk = if (directUpdates || cardScanner) 26 else 24; targetSdk = 36; versionCode = playVersionCode ?: androidVersionCode; versionName = releaseVersion

 if (cardScanner) ndk { abiFilters += setOf("arm64-v8a", "x86_64") }
 testInstrumentationRunner = "androidx.test.runner.AndroidJUnitRunner" }


 buildTypes {
    debug { applicationIdSuffix = ".prototype"; versionNameSuffix = "-dev"; buildConfigField("boolean","PROTOTYPE","true") }
    release {
        isMinifyEnabled = true; isShrinkResources = true
        buildConfigField("boolean","PROTOTYPE","false")
        proguardFiles(getDefaultProguardFile("proguard-android-optimize.txt"),"proguard-rules.pro")
    }
    // Release-style performance with the existing local prototype's identity/signature.
    create("optimized") {
        initWith(getByName("release"))
        applicationIdSuffix = ".prototype"
        versionNameSuffix = "-dev"
        signingConfig = signingConfigs.getByName("debug")
        buildConfigField("boolean", "PROTOTYPE", "true")
        matchingFallbacks += listOf("release")
    }
    create("profile") {
        initWith(getByName("release")); applicationIdSuffix = ".prototype.profile"
        isMinifyEnabled = false; isShrinkResources = false; isDebuggable = false
        signingConfig = signingConfigs.getByName("debug")
        buildConfigField("boolean","PROTOTYPE","true")
        matchingFallbacks += listOf("release")
    }
    create("benchmark") {
        initWith(getByName("release")); applicationIdSuffix = ".prototype.benchmark"
        signingConfig = signingConfigs.getByName("debug")
        buildConfigField("boolean","PROTOTYPE","true")

        matchingFallbacks += listOf("release")
    }
 }

    if (directUpdates) buildTypes.forEach { type ->
        sourceSets.getByName(type.name).manifest.srcFile("src/direct/AndroidManifest.xml")
    }

    dependenciesInfo { includeInApk = false; includeInBundle = false }
    // Release stays unsigned unless the existing signing identity is explicitly supplied.
    providers.gradleProperty("releaseSigningProperties").orNull?.let { suppliedPath ->
        val configFile = rootProject.file(suppliedPath).canonicalFile
        val properties = Properties().apply { configFile.inputStream().use { load(it) } }
        fun required(name: String) = requireNotNull(properties.getProperty(name)) { "Missing signing property: $name" }
        signingConfigs.create("releaseKey") {
            keyAlias = required("keyAlias")
            keyPassword = required("keyPassword")
            storePassword = required("storePassword")
            val path = providers.gradleProperty("releaseKeystore").orNull ?: required("storeFile")
            storeFile = File(path).let { if (it.isAbsolute) it else configFile.parentFile.resolve(it) }.canonicalFile
        }
        buildTypes.getByName("release").signingConfig = signingConfigs.getByName("releaseKey")
    }

 // Include local libraries so lint can find issues beyond the Activity host.
 lint { checkDependencies = true }
 buildFeatures { compose = true; buildConfig = true }
 compileOptions { isCoreLibraryDesugaringEnabled = true; sourceCompatibility = JavaVersion.VERSION_17; targetCompatibility = JavaVersion.VERSION_17 }
}
kotlin { jvmToolchain(21); compilerOptions { jvmTarget.set(org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_17) } }
dependencies {
 if (cardScanner) {
    implementation("androidx.compose.material:material-icons-core:1.7.8")
    implementation("dev.offlinescan:scanner-core:1.1.0")
    implementation("dev.offlinescan:scanner-processing-opencv:1.1.0")
    implementation("dev.offlinescan:scanner-ocr-tesseract:1.1.0")
 }
 if (directUpdates) {
    implementation("io.github.phillip9933:android-updater:1.0.0")
    implementation("androidx.work:work-runtime:2.11.2")
 }
 coreLibraryDesugaring("com.android.tools:desugar_jdk_libs:2.1.5")
 implementation("androidx.profileinstaller:profileinstaller:1.4.1")
 implementation("androidx.camera:camera-camera2:1.5.3")
 implementation("androidx.camera:camera-lifecycle:1.5.3")
 implementation("androidx.camera:camera-view:1.5.3")
 implementation(project(":feature:vault")); implementation(project(":core:import"))
 implementation("androidx.activity:activity-compose:1.10.1")
 implementation("androidx.fragment:fragment-ktx:1.8.9")
 implementation("androidx.lifecycle:lifecycle-viewmodel-ktx:2.9.2")
 implementation("androidx.lifecycle:lifecycle-runtime-compose:2.9.2")
 implementation("androidx.core:core-ktx:1.16.0")
 implementation("androidx.biometric:biometric:1.1.0")
 implementation("org.jetbrains.kotlinx:kotlinx-coroutines-android:1.10.2")
 implementation("com.google.zxing:core:3.5.3")

 androidTestImplementation("androidx.lifecycle:lifecycle-process:2.9.2")
 androidTestImplementation("androidx.test:runner:1.6.2")
 androidTestImplementation("androidx.test.ext:junit:1.2.1")
 androidTestImplementation("androidx.test.uiautomator:uiautomator:2.3.0")
}

android.sourceSets.getByName("androidTest").assets.srcDir(rootProject.file("shared/test-fixtures"))
android.sourceSets.getByName("main").kotlin.srcDir(if (directUpdates) "src/direct/kotlin" else "src/offline/kotlin")
if (directUpdates) android.sourceSets.getByName("androidTest").kotlin.srcDir("src/directAndroidTest/kotlin")

android.sourceSets.getByName("main").kotlin.srcDir(if (cardScanner) "src/cardScanner/kotlin" else "src/basicScanner/kotlin")
if (cardScanner) {
    android.sourceSets.getByName("main").assets.srcDir("src/cardScanner/assets")
    android.sourceSets.getByName("androidTest").kotlin.srcDir("src/cardScannerAndroidTest/kotlin")
}

// Opt-in instrumentation only: no installer fixtures or fault transport enter an app APK.
if (providers.gradleProperty("installerAcceptance").orNull == "true") {
    require(directUpdates) { "Installer acceptance requires the direct-update variant" }
    android.sourceSets.getByName("androidTest").kotlin.srcDir("src/installerAcceptanceAndroidTest/kotlin")
    dependencies { androidTestImplementation("com.squareup.okhttp3:okhttp:4.12.0") }
}
