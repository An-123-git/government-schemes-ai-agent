// Government Schemes of India – AI Agent : Android app
// Created by Anish CodeLab
plugins {
    id("com.android.application")
}

val appUrl: String = (project.findProperty("appUrl") as String?)?.trim().orEmpty()

android {
    namespace = "com.anishcodelab.govschemes"
    compileSdk = 35

    defaultConfig {
        applicationId = "com.anishcodelab.govschemes"
        minSdk = 24
        targetSdk = 34
        versionCode = 2
        versionName = "1.1.0"
        buildConfigField("String", "APP_URL", "\"$appUrl\"")
    }

    buildFeatures { buildConfig = true }

    lint { checkReleaseBuilds = false }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    buildTypes {
        release {
            isMinifyEnabled = false
            signingConfig = signingConfigs.getByName("debug")   // installable APK without a store account
        }
    }
}

tasks.register("checkAppUrl") {
    doLast {
        if (!appUrl.startsWith("https://")) {
            throw GradleException("Set your Streamlit website address: appUrl=https://your-app.streamlit.app")
        }
    }
}
tasks.named("preBuild") { dependsOn("checkAppUrl") }
