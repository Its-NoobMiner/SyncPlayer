import com.android.build.api.variant.impl.VariantOutputImpl

plugins { id("com.android.application"); id("org.jetbrains.kotlin.android"); id("org.jetbrains.kotlin.plugin.compose") }
android {
    namespace="ir.sculkmc.syncplayer"
    compileSdk=35
    defaultConfig {
        applicationId="ir.sculkmc.syncplayer"
        minSdk=26; targetSdk=35; versionCode=11100; versionName="1.11.0"
        ndk { abiFilters.addAll(listOf("arm64-v8a","armeabi-v7a","x86_64")) }
        testInstrumentationRunner="androidx.test.runner.AndroidJUnitRunner"
    }
    signingConfigs {
        create("releaseLocal") {
            storeFile=file(System.getenv("SYNCPLAYER_ANDROID_KEYSTORE") ?: "${System.getProperty("user.home")}/.syncplayer/android-release.jks")
            storePassword=System.getenv("SYNCPLAYER_ANDROID_STORE_PASSWORD")
            keyAlias="syncplayer"; keyPassword=System.getenv("SYNCPLAYER_ANDROID_STORE_PASSWORD")
        }
    }
    buildTypes { debug { applicationIdSuffix=".qa" }; release { isMinifyEnabled=false; signingConfig=signingConfigs.getByName("releaseLocal") } }
    buildFeatures { compose=true; buildConfig=true }
    compileOptions { sourceCompatibility=JavaVersion.VERSION_17; targetCompatibility=JavaVersion.VERSION_17 }
    kotlinOptions { jvmTarget="17" }
    sourceSets.getByName("main") {
        assets.srcDir(layout.buildDirectory.dir("generated/sharedAssets"))
        res.srcDir(layout.buildDirectory.dir("generated/sharedResources"))
    }
    packaging { jniLibs { useLegacyPackaging=false; pickFirsts.add("**/libc++_shared.so") } }
}
val sharedAssets by tasks.registering(Sync::class) {
    from("../../assets/Youtube.html"); from("../../assets/strings.json"); into(layout.buildDirectory.dir("generated/sharedAssets"))
    preserve { include("licenses/**") }
}
val sharedFont by tasks.registering(Copy::class) {
    from("../../assets/Vazirmatn.ttf"); rename { "vazirmatn.ttf" }; into(layout.buildDirectory.dir("generated/sharedResources/font"))
}
val sharedNotices by tasks.registering(Sync::class) {
    from("../../LICENSE"); from("../../android/README.md")
    from("../../licenses") { include("Vazirmatn-OFL.txt", "Lalezar-OFL.txt") }
    into(layout.buildDirectory.dir("generated/sharedAssets/licenses"))
}
val subtitleFont by tasks.registering(Copy::class) {
    from("../../assets/Lalezar-Regular.ttf"); rename { "lalezar.ttf" }; into(layout.buildDirectory.dir("generated/sharedResources/font"))
}
val subtitleRoundFont by tasks.registering(Copy::class) {
    from("../../assets/Vazirmatn-RD-Regular.ttf"); rename { "vazirmatn_rd.ttf" }; into(layout.buildDirectory.dir("generated/sharedResources/font"))
}
val playerIcons by tasks.registering(Exec::class) {
    val python=rootDir.parentFile.resolve(".venv/Scripts/python.exe")
    commandLine(if(python.exists())python.absolutePath else "python3",rootDir.parentFile.resolve("scripts/android_player_icons.py").absolutePath)
}
tasks.named("preBuild") { dependsOn(playerIcons,sharedAssets,sharedFont,subtitleFont,subtitleRoundFont,sharedNotices) }
dependencies {
    implementation("io.livekit:livekit-android:2.29.2")
    implementation(platform("androidx.compose:compose-bom:2025.04.00"))
    implementation("androidx.activity:activity-compose:1.10.1")
    implementation("androidx.compose.material3:material3")
    implementation("androidx.compose.material:material-icons-extended")
    implementation("androidx.lifecycle:lifecycle-viewmodel-compose:2.9.0")
    implementation("androidx.lifecycle:lifecycle-runtime-compose:2.9.0")
    implementation("androidx.media3:media3-exoplayer:1.8.0")
    implementation("androidx.media3:media3-ui:1.8.0")
    implementation("io.github.anilbeesetti:nextlib-media3ext:1.8.0-0.9.0")
    implementation("com.squareup.okhttp3:okhttp:4.12.0")
    implementation("org.jetbrains.kotlinx:kotlinx-coroutines-android:1.10.1")
    testImplementation("junit:junit:4.13.2")
    androidTestImplementation("androidx.test.ext:junit:1.2.1")
    androidTestImplementation("androidx.test:runner:1.6.2")
    androidTestImplementation(platform("androidx.compose:compose-bom:2025.04.00"))
    androidTestImplementation("androidx.compose.ui:ui-test-junit4")
}

androidComponents.onVariants(androidComponents.selector().withBuildType("release")) { variant ->
    // AGP 8.11 exposes the package filename through its output implementation.
    val output = variant.outputs.single() as VariantOutputImpl
    output.outputFileName.set("SyncPlayer-${output.versionName.get()}-r${output.versionCode.get()}-universal.apk")
}
