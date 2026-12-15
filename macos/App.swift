import AppKit
import UniformTypeIdentifiers
import WebKit

// Host only loopback pages. No native bridge is exposed to the web content.
final class Playground: NSObject, NSApplicationDelegate, WKNavigationDelegate, WKUIDelegate,
  WKDownloadDelegate
{
  var window: NSWindow!
  var view: WKWebView!
  var worker: Process?
  var attempts = 0
  #if CN_PROFILE
    let port = 8791
    let useCN = true
  #else
    let port = 8790
    let useCN = false
  #endif
  lazy var home = URL(string: "http://127.0.0.1:\(port)/")!

  func applicationDidFinishLaunching(_ notification: Notification) {
    let menu = NSMenu()
    let main = NSMenu()
    menu.addItem(withTitle: "Playground", action: nil, keyEquivalent: "").submenu = main
    main.addItem(withTitle: "在浏览器中打开", action: #selector(browser), keyEquivalent: "b").target = self
    main.addItem(withTitle: "返回阵型库", action: #selector(library), keyEquivalent: "l").target = self
    main.addItem(
      withTitle: "退出 Playground", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q"
    )
    let edit = NSMenu(title: "编辑")
    menu.addItem(withTitle: "编辑", action: nil, keyEquivalent: "").submenu = edit
    for (name, selector, key) in [
      ("撤销", "undo:", "z"), ("剪切", "cut:", "x"), ("复制", "copy:", "c"), ("粘贴", "paste:", "v"),
      ("全选", "selectAll:", "a"),
    ] {
      edit.addItem(withTitle: name, action: NSSelectorFromString(selector), keyEquivalent: key)
    }
    NSApp.mainMenu = menu
    window = NSWindow(
      contentRect: NSRect(x: 0, y: 0, width: 1240, height: 815),
      styleMask: [.titled, .closable, .resizable, .miniaturizable], backing: .buffered, defer: false
    )
    window.title =
      useCN
      ? "Clash Playground · 国服 19.100.1 | 建筑与墙血量实验 · 非原生战斗"
      : "Clash Playground · Mac  |  离线阵型与 TH18 近似验证"
    window.minSize = NSSize(width: 720, height: 550)
    window.center()
    view = WKWebView(frame: .zero)
    view.navigationDelegate = self
    view.uiDelegate = self
    view.allowsBackForwardNavigationGestures = true
    window.contentView = view
    window.makeKeyAndOrderFront(nil)
    NSApp.activate(ignoringOtherApps: true)
    check()
  }
  @objc func browser() { NSWorkspace.shared.open(home) }
  @objc func library() { view.load(URLRequest(url: home)) }
  func fail(_ text: String) {
    let alert = NSAlert()
    alert.messageText = "本地服务启动失败"
    alert.informativeText = text
    alert.runModal()
    NSApp.terminate(nil)
  }
  func check() {
    let request = URLRequest(
      url: home.appendingPathComponent("health"), cachePolicy: .reloadIgnoringLocalCacheData,
      timeoutInterval: 1)
    URLSession.shared.dataTask(with: request) { data, _, _ in
      DispatchQueue.main.async {
        if let data = data,
          let status = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
          status["app"] as? String == "PlaygroundMac/1",
          (status["cn"] is [String: Any]) == self.useCN
        {
          self.library()
          return
        }
        if self.worker == nil {
          let proc = Process()
          proc.executableURL = URL(fileURLWithPath: "/usr/bin/python3")
          proc.arguments = [
            "-B", Bundle.main.resourceURL!.appendingPathComponent("macos/server.py").path,
          ]
          proc.arguments?.append(contentsOf: ["--port", String(self.port)])
          if self.useCN {
            proc.arguments?.append(contentsOf: [
              "--cn-profile",
              Bundle.main.resourceURL!.appendingPathComponent("macos/profile.json").path,
            ])
          }
          do {
            try proc.run()
            self.worker = proc
          } catch {
            self.fail(error.localizedDescription)
            return
          }
        }
        self.attempts += 1
        if self.attempts > 60 || self.worker?.isRunning != true {
          self.fail("检查 \(self.port) 端口和系统 Python 3，或使用项目中的启动脚本查看详情。")
          return
        }
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.15) { self.check() }
      }
    }.resume()
  }
  func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { true }
  func applicationWillTerminate(_ notification: Notification) {
    if worker?.isRunning == true { worker?.terminate() }
  }
  func webView(
    _ webView: WKWebView, decidePolicyFor action: WKNavigationAction,
    decisionHandler: @escaping (WKNavigationActionPolicy) -> Void
  ) {
    guard let url = action.request.url else {
      decisionHandler(.cancel)
      return
    }
    if action.shouldPerformDownload && url.scheme == "blob" {
      decisionHandler(.download)
      return
    }
    if url.scheme == "http" && url.host == home.host && url.port == home.port {
      decisionHandler(.allow)
      return
    }
    if url.scheme == "https" && action.navigationType == .linkActivated {
      NSWorkspace.shared.open(url)
    }
    decisionHandler(.cancel)
  }
  func webView(
    _ webView: WKWebView, navigationAction: WKNavigationAction, didBecome download: WKDownload
  ) { download.delegate = self }
  func download(
    _ download: WKDownload, decideDestinationUsing response: URLResponse, suggestedFilename: String,
    completionHandler: @escaping (URL?) -> Void
  ) {
    let panel = NSSavePanel()
    panel.allowedContentTypes = [.json]
    panel.nameFieldStringValue = suggestedFilename
    panel.beginSheetModal(for: window) { result in
      completionHandler(result == .OK ? panel.url : nil)
    }
  }
  func webView(
    _ webView: WKWebView, runOpenPanelWith parameters: WKOpenPanelParameters,
    initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping ([URL]?) -> Void
  ) {
    let panel = NSOpenPanel()
    panel.allowedContentTypes = [.json]
    panel.beginSheetModal(for: window) { result in
      completionHandler(result == .OK ? panel.urls : nil)
    }
  }
  func webView(
    _ webView: WKWebView, runJavaScriptConfirmPanelWithMessage message: String,
    initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping (Bool) -> Void
  ) {
    let panel = NSAlert()
    panel.messageText = message
    panel.addButton(withTitle: "确定")
    panel.addButton(withTitle: "取消")
    panel.beginSheetModal(for: window) { completionHandler($0 == .alertFirstButtonReturn) }
  }
}
let app = NSApplication.shared
let delegate = Playground()
app.delegate = delegate
app.setActivationPolicy(.regular)
app.run()
