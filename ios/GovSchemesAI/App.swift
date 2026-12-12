import UIKit
import WebKit

@main
final class AppDelegate: UIResponder, UIApplicationDelegate {
    var window: UIWindow?

    func application(_ application: UIApplication,
                     didFinishLaunchingWithOptions launchOptions: [UIApplication.LaunchOptionsKey: Any]?) -> Bool {
        window = UIWindow(frame: UIScreen.main.bounds)
        window?.rootViewController = WebViewController()
        window?.makeKeyAndVisible()
        return true
    }
}

/// Shows the Government Schemes website full screen, like the Android app.
final class WebViewController: UIViewController, WKNavigationDelegate, WKUIDelegate {
    private var webView: WKWebView!
    private let voice = VoiceBridge()
    private let spinner = UIActivityIndicatorView(style: .large)
    private let navy = UIColor(red: 14 / 255, green: 37 / 255, blue: 82 / 255, alpha: 1)
    private var triedFallback = false

    private var base: String {
        let raw = (Bundle.main.object(forInfoDictionaryKey: "AppURL") as? String ?? "")
            .trimmingCharacters(in: .whitespacesAndNewlines)
        return raw.hasSuffix("/") ? String(raw.dropLast()) : raw
    }
    private var homeHost: String? { URL(string: base)?.host }

    // Hides Streamlit's "Built with Streamlit" bar and badges, as in the Android app
    private static let hideBadges = """
    (function(){var s=document.createElement('style');
    s.textContent='[class*=viewerBadge],[class*=profileContainer],[data-testid=appCreatorAvatar],a[href*="streamlit.io/cloud"]{display:none!important}';
    (document.head||document.documentElement).appendChild(s);})();
    """

    override var preferredStatusBarStyle: UIStatusBarStyle { .lightContent }

    override func viewDidLoad() {
        super.viewDidLoad()
        view.backgroundColor = navy

        let config = WKWebViewConfiguration()
        config.allowsInlineMediaPlayback = true
        config.mediaTypesRequiringUserActionForPlayback = []
        config.websiteDataStore = .default()
        let content = WKUserContentController()
        content.addUserScript(WKUserScript(source: voice.shimScript(), injectionTime: .atDocumentStart,
                                           forMainFrameOnly: false))
        content.addUserScript(WKUserScript(source: Self.hideBadges, injectionTime: .atDocumentEnd,
                                           forMainFrameOnly: true))
        content.add(voice, name: "voice")
        config.userContentController = content

        webView = WKWebView(frame: .zero, configuration: config)
        voice.webView = webView
        webView.navigationDelegate = self
        webView.uiDelegate = self
        webView.isOpaque = false
        webView.backgroundColor = navy
        webView.scrollView.backgroundColor = navy
        webView.allowsBackForwardNavigationGestures = true
        webView.translatesAutoresizingMaskIntoConstraints = false
        view.addSubview(webView)

        spinner.color = .white
        spinner.translatesAutoresizingMaskIntoConstraints = false
        view.addSubview(spinner)

        NSLayoutConstraint.activate([
            webView.leadingAnchor.constraint(equalTo: view.leadingAnchor),
            webView.trailingAnchor.constraint(equalTo: view.trailingAnchor),
            webView.topAnchor.constraint(equalTo: view.safeAreaLayoutGuide.topAnchor),
            webView.bottomAnchor.constraint(equalTo: view.bottomAnchor),
            spinner.centerXAnchor.constraint(equalTo: view.centerXAnchor),
            spinner.centerYAnchor.constraint(equalTo: view.centerYAnchor),
        ])

        let refresh = UIRefreshControl()
        refresh.tintColor = .white
        refresh.addTarget(self, action: #selector(reloadPage(_:)), for: .valueChanged)
        webView.scrollView.refreshControl = refresh

        loadHome()
    }

    private func loadHome() {
        triedFallback = false
        spinner.startAnimating()
        // "/~/+/" opens the app without Streamlit's frame
        if let url = URL(string: base + "/~/+/") {
            webView.load(URLRequest(url: url))
        }
    }

    @objc private func reloadPage(_ sender: UIRefreshControl) {
        sender.endRefreshing()
        if webView.url == nil || webView.url?.scheme == "about" { loadHome() } else { webView.reload() }
    }

    private func isOurs(_ host: String) -> Bool {
        host == homeHost || host.hasSuffix("streamlit.app") || host.hasSuffix("streamlit.io")
    }

    // MARK: navigation

    func webView(_ webView: WKWebView, decidePolicyFor navigationAction: WKNavigationAction,
                 decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        guard let url = navigationAction.request.url else { decisionHandler(.allow); return }
        if url.scheme == "govschemes" {               // "Try again" on the offline page
            decisionHandler(.cancel)
            loadHome()
            return
        }
        let isMain = navigationAction.targetFrame?.isMainFrame ?? true
        if isMain, let scheme = url.scheme, ["http", "https"].contains(scheme), let host = url.host, !isOurs(host) {
            UIApplication.shared.open(url)            // other websites open in Safari
            decisionHandler(.cancel)
            return
        }
        decisionHandler(.allow)
    }

    func webView(_ webView: WKWebView, decidePolicyFor navigationResponse: WKNavigationResponse,
                 decisionHandler: @escaping (WKNavigationResponsePolicy) -> Void) {
        if navigationResponse.isForMainFrame, !triedFallback,
           let http = navigationResponse.response as? HTTPURLResponse, http.statusCode >= 400,
           let url = URL(string: base + "/") {
            triedFallback = true                      // the frameless address didn't work: use the normal one
            decisionHandler(.cancel)
            webView.load(URLRequest(url: url))
            return
        }
        decisionHandler(.allow)
    }

    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        spinner.stopAnimating()
    }

    func webView(_ webView: WKWebView, didFail navigation: WKNavigation!, withError error: Error) {
        showOffline(error)
    }

    func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) {
        showOffline(error)
    }

    private func showOffline(_ error: Error) {
        if (error as NSError).code == NSURLErrorCancelled { return }
        spinner.stopAnimating()
        let html = """
        <html><head><meta name="viewport" content="width=device-width,initial-scale=1"></head>
        <body style="background:#0E2552;color:#fff;font-family:-apple-system,sans-serif;text-align:center;padding:60px 24px">
        <h2>No internet connection</h2>
        <p style="color:#cfd8ea">Please check your internet and try again.</p>
        <a href="govschemes://retry" style="display:inline-block;margin-top:20px;padding:14px 28px;background:#138808;
        color:#fff;border-radius:10px;text-decoration:none;font-weight:600">Try again</a></body></html>
        """
        webView.loadHTMLString(html, baseURL: nil)
    }

    // Links that open a new window
    func webView(_ webView: WKWebView, createWebViewWith configuration: WKWebViewConfiguration,
                 for navigationAction: WKNavigationAction, windowFeatures: WKWindowFeatures) -> WKWebView? {
        if let url = navigationAction.request.url {
            if let host = url.host, isOurs(host) { webView.load(URLRequest(url: url)) } else { UIApplication.shared.open(url) }
        }
        return nil
    }

    // Our own website may use the microphone (Bhashini voice recording); nothing else may.
    func webView(_ webView: WKWebView, requestMediaCapturePermissionFor origin: WKSecurityOrigin,
                 initiatedByFrame frame: WKFrameInfo, type: WKMediaCaptureType,
                 decisionHandler: @escaping (WKPermissionDecision) -> Void) {
        decisionHandler(type == .microphone && origin.host == homeHost ? .grant : .deny)
    }

    // Plain alert/confirm dialogs from the page
    func webView(_ webView: WKWebView, runJavaScriptAlertPanelWithMessage message: String,
                 initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping () -> Void) {
        let alert = UIAlertController(title: nil, message: message, preferredStyle: .alert)
        alert.addAction(UIAlertAction(title: "OK", style: .default) { _ in completionHandler() })
        present(alert, animated: true)
    }
}
