// NetSet: a menu bar app that changes the wired network port's IP.
// The network work is done by backend.py (in the app's Resources); this file is only the menu.

import AppKit
import ServiceManagement

final class NetSet: NSObject, NSApplicationDelegate, NSMenuDelegate {
    let statusItem = NSStatusBar.system.statusItem(withLength: NSStatusItem.variableLength)
    let menu = NSMenu()
    // The Python the app was built with, else the first one this Mac has (macOS's own is last: it may ask
    // to install Apple's command line tools).
    let python = ([Bundle.main.object(forInfoDictionaryKey: "NetSetPython") as? String ?? "",
                   "/opt/homebrew/bin/python3", "/usr/local/bin/python3",
                   "/Library/Frameworks/Python.framework/Versions/Current/bin/python3"]
                  .first { !$0.isEmpty && FileManager.default.isExecutableFile(atPath: $0) }) ?? "/usr/bin/python3"
    let backend = Bundle.main.path(forResource: "backend", ofType: "py") ?? ""
    let askpass = Bundle.main.path(forResource: "askpass", ofType: "sh") ?? ""
    var busy = false

    func applicationDidFinishLaunching(_ notification: Notification) {
        statusItem.button?.image = NSImage(systemSymbolName: "network", accessibilityDescription: "NetSet")
        statusItem.button?.imagePosition = .imageLeading
        menu.delegate = self
        statusItem.menu = menu
        refreshTooltip()
    }

    // ----- Talking to backend.py -----

    func run(_ args: [String], admin: Bool) -> [String: Any] {
        let process = Process(), out = Pipe(), err = Pipe()
        if admin {
            // sudo, so Touch ID works once `netset touchid` has turned it on. When Touch ID can't be used,
            // sudo shows askpass.sh's password box instead. The command runs as root, so it needs no further password.
            process.executableURL = URL(fileURLWithPath: "/usr/bin/sudo")
            process.arguments = ["-A", "--", python, "-B", backend] + args   // -B: no cache files in the signed app
            var env = ProcessInfo.processInfo.environment
            env["SUDO_ASKPASS"] = askpass
            process.environment = env
        } else {
            process.executableURL = URL(fileURLWithPath: python)
            process.arguments = ["-B", backend] + args
        }
        process.standardOutput = out
        process.standardError = err
        do { try process.run() } catch { return ["error": "Couldn't start: \(error.localizedDescription)"] }
        let data = out.fileHandleForReading.readDataToEndOfFile()
        let errText = String(data: err.fileHandleForReading.readDataToEndOfFile(), encoding: .utf8) ?? ""
        process.waitUntilExit()
        if let json = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any] { return json }
        if errText.contains("(-128)") || errText.contains("no password was provided") {
            return ["cancelled": true]   // Cancel in the admin prompt
        }
        if errText.contains("incorrect password attempt") { return ["error": "Wrong password. Nothing changed."] }
        let text = errText.trimmingCharacters(in: .whitespacesAndNewlines)
        return ["error": text.isEmpty ? "Something went wrong." : text]
    }

    func inBackground(_ args: [String], admin: Bool, label: String, then: @escaping ([String: Any]) -> Void) {
        setBusy(label)
        DispatchQueue.global().async {
            let result = self.run(args, admin: admin)
            DispatchQueue.main.async {
                self.setBusy(nil)
                if result["cancelled"] != nil { return }
                if let error = result["error"] as? String { return self.alert("NetSet", error) }
                then(result)
            }
        }
    }

    // ----- The menu (rebuilt each time it opens, so it always shows the current address) -----

    func menuNeedsUpdate(_ menu: NSMenu) {
        menu.removeAllItems()
        if busy {
            menu.addItem(plain("Working… (an admin prompt may be open)"))
        } else {
            let result = run(["status"], admin: false)
            let status = result["status"] as? [String: Any]
            menu.addItem(plain(status.map(describe) ?? (result["error"] as? String ?? "No wired port found.")))
            if status != nil {
                menu.addItem(.separator())
                let method = status?["method"] as? String
                for p in result["presets"] as? [[String: Any]] ?? [] {
                    let item = action(p["label"] as? String ?? "", #selector(pickPreset(_:)))
                    item.representedObject = [p["target"] as? String ?? "", p["mask"] as? String ?? ""]
                    item.state = p["current"] as? Bool == true ? .on : .off
                    menu.addItem(item)
                }
                let dhcp = action("DHCP (automatic)", #selector(pickDHCP))
                dhcp.state = method == "DHCP" ? .on : .off
                menu.addItem(dhcp)
                menu.addItem(.separator())
                menu.addItem(action("Find gear on the cable…", #selector(findGear)))
                menu.addItem(action("Other address…", #selector(otherAddress)))
            }
            let saved = result["presets"] as? [[String: Any]] ?? []
            if !saved.isEmpty {
                let remove = NSMenu()
                for (i, p) in saved.enumerated() {
                    let item = action(p["label"] as? String ?? "", #selector(removePreset(_:)))
                    item.tag = i
                    remove.addItem(item)
                }
                let holder = plain("Remove a preset")
                holder.submenu = remove
                menu.addItem(holder)
            }
        }
        menu.addItem(.separator())
        let login = action("Open at login", #selector(toggleLogin))
        login.state = SMAppService.mainApp.status == .enabled ? .on : .off
        menu.addItem(login)
        menu.addItem(action("Quit NetSet", #selector(quit)))
    }

    func describe(_ status: [String: Any]) -> String {
        let ips = (status["ips"] as? [[String: Any]] ?? []).compactMap { $0["ip"] as? String }
        let method = status["method"] as? String ?? ""
        let note = method == "DHCP" && ips.first?.hasPrefix("169.254.") == true ? ", no DHCP server" : ""
        return "Wired: \(ips.isEmpty ? "no address" : ips.joined(separator: ", ")) (\(method)\(note))"
    }

    func plain(_ title: String) -> NSMenuItem {
        NSMenuItem(title: title, action: nil, keyEquivalent: "")
    }

    func action(_ title: String, _ selector: Selector) -> NSMenuItem {
        let item = NSMenuItem(title: title, action: selector, keyEquivalent: "")
        item.target = self
        return item
    }

    // ----- Actions -----

    @objc func pickPreset(_ sender: NSMenuItem) {
        let preset = sender.representedObject as? [String] ?? ["", ""]
        change(["set", preset[0]] + (preset[1].isEmpty ? [] : [preset[1]]))
    }

    @objc func removePreset(_ sender: NSMenuItem) {
        let result = run(["remove", String(sender.tag)], admin: false)
        if let error = result["error"] as? String { return alert("NetSet", error) }
        flash("Removed: \(sender.title)")
    }

    @objc func pickDHCP() { change(["dhcp"]) }

    /// saveAs: [target, mask, name] to keep as a preset once the change has worked.
    func change(_ args: [String], saveAs: [String]? = nil) {
        inBackground(args, admin: true, label: "Changing…") { result in
            if let status = result["status"] as? [String: Any] { self.flash(self.describe(status)) }
            guard let saveAs = saveAs else { return }
            let saved = self.run(["save"] + saveAs, admin: false)
            if let error = saved["error"] as? String { self.alert("Couldn't save the preset", error) }
        }
    }

    /// Puts a "Save as preset" tick box and a name field under an alert's own control.
    /// Typing a name counts as ticking the box.
    func withPresetControls(_ top: NSView) -> (view: NSView, box: NSButton, name: NSTextField) {
        let width = max(top.frame.width, 300)
        let box = NSButton(checkboxWithTitle: "Save as preset in the menu", target: nil, action: nil)
        box.frame = NSRect(x: 0, y: 32, width: width, height: 20)
        let name = NSTextField(frame: NSRect(x: 0, y: 0, width: width, height: 24))
        name.placeholderString = "Preset name (optional), like Barco E2"
        top.frame.origin = NSPoint(x: 0, y: 64)
        let view = NSView(frame: NSRect(x: 0, y: 0, width: width, height: 64 + top.frame.height))
        [top, box, name].forEach(view.addSubview)
        return (view, box, name)
    }

    func presetRequest(_ target: String, _ mask: String, _ controls: (view: NSView, box: NSButton, name: NSTextField)) -> [String]? {
        let name = controls.name.stringValue.trimmingCharacters(in: .whitespaces)
        return controls.box.state == .on || !name.isEmpty ? [target, mask, name] : nil
    }

    @objc func findGear() {
        inBackground(["find"], admin: true, label: "Listening…") { result in
            let found = result["found"] as? [[String: Any]] ?? []
            if found.isEmpty {
                return self.alert("Heard nothing", "No gear spoke up in 5 seconds. Quiet gear may need another try, or pick a range you know.")
            }
            let picker = NSPopUpButton(frame: NSRect(x: 0, y: 0, width: 300, height: 26))
            for f in found {
                let count = f["count"] as? Int ?? 0
                picker.addItem(withTitle: "\(f["label"] as? String ?? "")   \(count) device\(count == 1 ? "" : "s")"
                               + (f["mine"] as? Bool == true ? "   (you're on it)" : ""))
            }
            let alert = NSAlert()
            alert.messageText = "Gear found on the cable"
            alert.informativeText = "Pick a range to join. NetSet will find a free address in it."
            let controls = self.withPresetControls(picker)
            alert.accessoryView = controls.view
            alert.addButton(withTitle: "Join")
            alert.addButton(withTitle: "Cancel")
            NSApp.activate(ignoringOtherApps: true)
            if alert.runModal() == .alertFirstButtonReturn,
               let range = found[picker.indexOfSelectedItem]["range"] as? String {
                self.change(["set", range], saveAs: self.presetRequest(range, "", controls))
            }
        }
    }

    @objc func otherAddress() {
        let field = NSTextField(frame: NSRect(x: 0, y: 0, width: 300, height: 24))
        field.placeholderString = "192.168.0.50   or   10.0.5"
        let alert = NSAlert()
        alert.messageText = "Other address"
        alert.informativeText = "Type an address, or a range (first three numbers) to find a free one. Add a subnet mask after a space if needed."
        let controls = withPresetControls(field)
        alert.accessoryView = controls.view
        alert.addButton(withTitle: "Set")
        alert.addButton(withTitle: "Cancel")
        alert.window.initialFirstResponder = field
        NSApp.activate(ignoringOtherApps: true)
        guard alert.runModal() == .alertFirstButtonReturn else { return }
        let parts = field.stringValue.split(separator: " ").map(String.init)
        if !parts.isEmpty && parts.count <= 2 {
            change(["set"] + parts, saveAs: presetRequest(parts[0], parts.count == 2 ? parts[1] : "", controls))
        }
    }

    @objc func toggleLogin() {
        do {
            if SMAppService.mainApp.status == .enabled { try SMAppService.mainApp.unregister() }
            else { try SMAppService.mainApp.register() }
        } catch {
            alert("Open at login", "macOS didn't allow it: \(error.localizedDescription). You can add NetSet in System Settings > General > Login Items.")
        }
    }

    @objc func quit() { NSApp.terminate(nil) }

    // ----- Feedback -----

    func setBusy(_ label: String?) {
        busy = label != nil
        statusItem.button?.title = label.map { " " + $0 } ?? ""
    }

    func flash(_ text: String) {
        statusItem.button?.title = " " + text.replacingOccurrences(of: "Wired: ", with: "")
        statusItem.button?.toolTip = text
        DispatchQueue.main.asyncAfter(deadline: .now() + 6) { if !self.busy { self.statusItem.button?.title = "" } }
    }

    func refreshTooltip() {
        DispatchQueue.global().async {
            let status = self.run(["status"], admin: false)["status"] as? [String: Any]
            DispatchQueue.main.async { self.statusItem.button?.toolTip = status.map(self.describe) ?? "NetSet" }
        }
    }

    func alert(_ title: String, _ text: String) {
        let alert = NSAlert()
        alert.messageText = title
        alert.informativeText = text
        NSApp.activate(ignoringOtherApps: true)
        alert.runModal()
    }
}

let app = NSApplication.shared
let netSet = NetSet()
if CommandLine.arguments.contains("--selftest") {
    // Print the menu as it would appear, then quit. Used by build.sh.
    netSet.menuNeedsUpdate(netSet.menu)
    for item in netSet.menu.items {
        print(item.isSeparatorItem ? "---" : item.title + (item.state == .on ? "  ✓" : "") + (item.isEnabled && item.action != nil ? "" : "  (label)"))
    }
    exit(0)
}
app.setActivationPolicy(.accessory)
app.delegate = netSet
app.run()
