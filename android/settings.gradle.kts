pluginManagement {
    repositories { google(); mavenCentral(); gradlePluginPortal(); maven("https://maven.aliyun.com/repository/google") }
}
dependencyResolutionManagement {
    repositoriesMode.set(RepositoriesMode.FAIL_ON_PROJECT_REPOS)
    repositories { google(); mavenCentral(); maven("https://maven.aliyun.com/repository/google"); maven("https://jitpack.io") { content { includeGroup("com.github.davidliu") } } }
}
rootProject.name="SyncPlayerAndroid"
include(":app")
