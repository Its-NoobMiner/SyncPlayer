import QtQuick
import QtWebEngine
import QtWebChannel

Item {
    id: root
    Component.onCompleted: backend.youtubePageReady()
    WebChannel {
        id: channel
        Component.onCompleted: registerObject("syncbridge",backend.youtubeBridge)
    }
    WebEngineProfile {
        id: youtubeProfile
        offTheRecord: true
        httpCacheType: WebEngineProfile.MemoryHttpCache
        persistentCookiesPolicy: WebEngineProfile.NoPersistentCookies
    }
    WebEngineView {
        id: web
        objectName: "youtubeWebView"
        profile: youtubeProfile
        webChannel: channel
        anchors.fill: parent
        url: backend.youtubePageUrl
        settings.localContentCanAccessRemoteUrls: false
        settings.localContentCanAccessFileUrls: false
        settings.playbackRequiresUserGesture: false
        onNavigationRequested: function(request) {
            if (request.isMainFrame && request.url.toString().indexOf(backend.youtubePageUrl) !== 0)
                request.action = WebEngineNavigationRequest.IgnoreRequest
        }
        onFullScreenRequested: function(request) {
            request.accept()
            if (backend.state.fullscreen !== request.toggleOn) backend.toggleFullscreen()
        }
        onLoadingChanged: function(info) {
            if (info.status === WebEngineView.LoadSucceededStatus) backend.youtubePageReady()
        }
    }
}
