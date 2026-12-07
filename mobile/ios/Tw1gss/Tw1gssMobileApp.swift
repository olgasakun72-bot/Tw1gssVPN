import SwiftUI
import UIKit
import Darwin

@main
struct Tw1gssMobileApp: App {
    var body: some Scene {
        WindowGroup { ContentView() }
    }
}

/// One bundled region. The list ships inside the app, so "our servers" are on
/// screen at the first launch and without internet.
struct Server: Identifiable, Hashable {
    let name: String
    let country: String
    let city: String
    let host: String
    let port: Int
    var ping: Int = -1                 // milliseconds, -1 = not measured

    var id: String { "\(host):\(port)" }
    var title: String { name.isEmpty ? host : name }
    var subtitle: String { "\(host):\(port)" }
    var glyph: String { country.isEmpty ? "?" : String(country.prefix(2)).uppercased() }

    static func all() -> [Server] {
        guard let url = Bundle.main.url(forResource: "servers", withExtension: "json"),
              let data = try? Data(contentsOf: url),
              let rows = try? JSONSerialization.jsonObject(with: data) as? [[String: Any]] else {
            return []
        }
        return rows.compactMap { row in
            guard let host = row["host"] as? String, !host.isEmpty,
                  let port = row["port"] as? Int, (1...65535).contains(port) else { return nil }
            return Server(name: row["name"] as? String ?? host,
                          country: row["country"] as? String ?? "",
                          city: row["city"] as? String ?? "",
                          host: host, port: port)
        }
    }

    /// One TCP handshake to the relay port: cheap and honest, no payload sent.
    func measure() async -> Int {
        guard let port = NWPort(port) else { return -1 }
        return await withCheckedContinuation { continuation in
            DispatchQueue.global(qos: .utility).async {
                let started = DispatchTime.now().uptimeNanoseconds
                var address = sockaddr_in()
                address.sin_family = sa_family_t(AF_INET)
                address.sin_port = port.bigEndian
                guard inet_pton(AF_INET, host, &address.sin_addr) == 1 else {
                    continuation.resume(returning: -1)
                    return
                }
                let fd = socket(AF_INET, SOCK_STREAM, 0)
                guard fd >= 0 else { continuation.resume(returning: -1); return }
                defer { close(fd) }
                var timeout = timeval(tv_sec: 2, tv_usec: 0)
                setsockopt(fd, SOL_SOCKET, SO_SNDTIMEO, &timeout, socklen_t(MemoryLayout<timeval>.size))
                setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &timeout, socklen_t(MemoryLayout<timeval>.size))
                let result = withUnsafePointer(to: &address) { pointer in
                    pointer.withMemoryRebound(to: sockaddr.self, capacity: 1) { sockaddrPointer in
                        connect(fd, sockaddrPointer, socklen_t(MemoryLayout<sockaddr_in>.size))
                    }
                }
                if result != 0 { continuation.resume(returning: -1); return }
                let elapsed = (DispatchTime.now().uptimeNanoseconds - started) / 1_000_000
                continuation.resume(returning: Int(elapsed))
            }
        }
    }
}

private func NWPort(_ value: Int) -> UInt16? {
    return UInt16(exactly: value)
}

struct ContentView: View {
    @Environment(\.scenePhase) private var scenePhase
    @AppStorage("port") private var port = "1080"
    @AppStorage("server") private var serverKey = ""
    @State private var catalogue: [Server] = Server.all()
    @State private var selected: Server?
    @State private var running = false
    @State private var activePort = 0
    @State private var startedAt: Date?
    @State private var speedKB = 0.0
    @State private var lastBytes = 0
    @State private var lastSample = Date()
    @State private var showServers = false
    @State private var message = ""
    @State private var page = 0
    @State private var pulse = false

    // Violet palette shared with the desktop app (#10002b … #e0aaff).
    private let background = Color(red: 16 / 255, green: 0 / 255, blue: 43 / 255)
    private let cardColour = Color(red: 36 / 255, green: 0 / 255, blue: 70 / 255)
    private let lift = Color(red: 45 / 255, green: 10 / 255, blue: 82 / 255)
    private let accent = Color(red: 199 / 255, green: 125 / 255, blue: 255 / 255)
    private let accentSoft = Color(red: 224 / 255, green: 170 / 255, blue: 255 / 255)
    private let muted = Color(red: 185 / 255, green: 163 / 255, blue: 214 / 255)
    private let dim = Color(red: 141 / 255, green: 118 / 255, blue: 173 / 255)
    private let green = Color(red: 94 / 255, green: 242 / 255, blue: 176 / 255)

    private let timer = Timer.publish(every: 1, on: .main, in: .common).autoconnect()

    var body: some View {
        VStack(spacing: 8) {
            capsule
            TabView(selection: $page) {
                homeScreen.tag(0).tabItem { Label("tab_home", systemImage: "house") }
                serversScreen.tag(1).tabItem { Label("tab_servers", systemImage: "globe") }
                settingsScreen.tag(2).tabItem { Label("tab_settings", systemImage: "slider.horizontal.3") }
                helpScreen.tag(3).tabItem { Label("tab_help", systemImage: "questionmark.circle") }
            }
            .accentColor(accent)
        }
        .background(background.ignoresSafeArea())
        .onReceive(timer) { _ in sample() }
        .onChange(of: scenePhase) { phase in
            if phase == .background { stop() }
        }
        .onAppear {
            if let saved = catalogue.first(where: { $0.id == serverKey }) { selected = saved }
            if tw_proxy_running() != 0 { running = true; activePort = Int(port) ?? 0; startedAt = Date() }
        }
        .sheet(isPresented: $showServers) {
            serverSheet
        }
    }

    /* ------------------------------------------------------------- capsule */
    private var capsule: some View {
        HStack(spacing: 0) {
            Button { showServers = true } label: {
                HStack(spacing: 8) {
                    Circle().fill(running ? green : dim).frame(width: 9, height: 9)
                    VStack(alignment: .leading, spacing: 1) {
                        Text("cell_region").font(.system(size: 9, weight: .bold)).foregroundColor(dim)
                        Text(selected?.glyph ?? NSLocalizedString("region_none", comment: ""))
                            .font(.system(size: 13, weight: .bold)).foregroundColor(.white)
                    }
                    Image(systemName: "chevron.down").font(.system(size: 11, weight: .bold))
                        .foregroundColor(muted)
                }
                .frame(maxWidth: .infinity, alignment: .center)
                .padding(.vertical, 6)
            }
            .accessibilityIdentifier("capsule_region")

            cell("cell_time", value: running ? elapsed : "00:00:00")
            cell("cell_speed", value: running ? speedText : NSLocalizedString("speed_off", comment: ""))
        }
        .padding(.horizontal, 8).padding(.vertical, 4)
        .background(RoundedRectangle(cornerRadius: 26).fill(lift)
            .overlay(RoundedRectangle(cornerRadius: 26).stroke(Color(red: 60/255, green: 9/255, blue: 108/255), lineWidth: 1)))
        .padding(.horizontal, 12).padding(.top, 8)
    }

    private func cell(_ label: String, value: String) -> some View {
        VStack(spacing: 1) {
            Text(LocalizedStringKey(label)).font(.system(size: 9, weight: .bold)).foregroundColor(dim)
            Text(value).font(.system(size: 13, weight: .bold)).foregroundColor(accentSoft)
                .accessibilityIdentifier(label == "cell_time" ? "capsule_time" : "capsule_speed")
        }
        .frame(maxWidth: .infinity)
    }

    /* --------------------------------------------------------------- home */
    private var homeScreen: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 10) {
                Text("title").font(.title2.bold()).foregroundColor(.white)
                Text("mobile_subtitle").font(.system(size: 10, weight: .bold)).foregroundColor(accent)
                ZStack {
                    Circle().fill(RadialGradient(colors: [accent.opacity(0.45), .clear],
                                                 center: .center, startRadius: 10, endRadius: 130))
                        .frame(width: 230, height: 230)
                        .scaleEffect(pulse ? 1.04 : 0.97)
                        .animation(.easeInOut(duration: 2.4).repeatForever(autoreverses: true), value: pulse)
                    Button { toggle() } label: {
                        VStack(spacing: 4) {
                            Image(systemName: running ? "checkmark.shield.fill" : "power")
                                .font(.system(size: 40, weight: .semibold))
                            Text(stateTitle).font(.system(size: 16, weight: .bold))
                            Text(running && activePort > 0 ? "127.0.0.1:\(activePort)" : "SOCKS5 · \(port)")
                                .font(.system(size: 11, weight: .semibold))
                                .foregroundColor(running ? background.opacity(0.7) : background.opacity(0.65))
                        }
                        .frame(width: 168, height: 168)
                        .foregroundColor(running ? .white : background)
                        .background(Circle().fill(running ? green : accent))
                        .overlay(Circle().stroke(running ? green : accentSoft, lineWidth: 2))
                        .shadow(color: (running ? green : accent).opacity(0.45), radius: 22)
                    }
                    .accessibilityIdentifier("power_button")
                }
                .frame(maxWidth: .infinity)
                .padding(.vertical, 6)
                .onAppear { pulse = true }

                Text(NSLocalizedString("state_on", comment: "") + (message.isEmpty ? "" : " · " + message))
                    .font(.system(size: 12)).foregroundColor(muted)
                    .frame(maxWidth: .infinity)

                HStack(spacing: 8) {
                    Button("copy_address") { copyAddress() }
                        .buttonStyle(PillButton())
                        .accessibilityIdentifier("copy_button")
                    Button("servers_title") { showServers = true }.buttonStyle(PillButton())
                }

                VStack(alignment: .leading, spacing: 6) {
                    Text("notice_short").font(.system(size: 12)).foregroundColor(muted)
                    Text("help_limits").font(.system(size: 11)).foregroundColor(dim)
                }
                .frame(maxWidth: .infinity, alignment: .leading)
                .padding(16).background(cardColour, in: RoundedRectangle(cornerRadius: 20))
            }
            .padding(18)
        }
    }

    private var stateTitle: String {
        NSLocalizedString(running ? "power_stop" : "power_connect", comment: "")
    }

    /* ------------------------------------------------------------ servers */
    private var serversScreen: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 10) {
                Text("servers_title").font(.title2.bold()).foregroundColor(.white)
                Text("servers_hint").font(.system(size: 12)).foregroundColor(muted)
                HStack {
                    Button("servers_ping") { measureAll() }.buttonStyle(PillButton())
                    Text("servers_status").font(.system(size: 11)).foregroundColor(dim)
                }
                ForEach(catalogue) { server in
                    Button { choose(server) } label: { row(server, chosen: server.id == serverKey) }
                        .buttonStyle(.plain)
                }
                VStack(alignment: .leading, spacing: 4) {
                    Text("servers_own").font(.system(size: 15, weight: .bold)).foregroundColor(.white)
                    Text("servers_own_hint").font(.system(size: 12)).foregroundColor(muted)
                }
                .frame(maxWidth: .infinity, alignment: .leading)
                .padding(16).background(cardColour, in: RoundedRectangle(cornerRadius: 20))
            }
            .padding(18)
        }
    }

    private func row(_ server: Server, chosen: Bool) -> some View {
        HStack(spacing: 10) {
            Text(server.glyph).font(.system(size: 11, weight: .bold)).foregroundColor(accentSoft)
                .frame(width: 34, height: 24)
                .background(RoundedRectangle(cornerRadius: 8).fill(lift))
            VStack(alignment: .leading, spacing: 1) {
                Text(server.title).font(.system(size: 14)).foregroundColor(.white).lineLimit(1)
                Text(server.subtitle).font(.system(size: 11)).foregroundColor(dim)
            }
            Spacer()
            Text(pingText(server.ping))
                .font(.system(size: 11, weight: .bold))
                .foregroundColor(pingColour(server.ping))
        }
        .padding(.horizontal, 12).padding(.vertical, 10)
        .background(RoundedRectangle(cornerRadius: 14)
            .fill(chosen ? Color(red: 90/255, green: 24/255, blue: 154/255) : cardColour)
            .overlay(RoundedRectangle(cornerRadius: 14).stroke(chosen ? accent : dim.opacity(0.4), lineWidth: 1)))
    }

    private var serverSheet: some View {
        NavigationView {
            ScrollView {
                VStack(spacing: 6) {
                    ForEach(catalogue) { server in
                        Button {
                            choose(server)
                            showServers = false
                        } label: { row(server, chosen: server.id == serverKey) }
                        .buttonStyle(.plain)
                    }
                }
                .padding(14)
            }
            .background(background.ignoresSafeArea())
            .navigationTitle("servers_title")
            .toolbar {
                ToolbarItem(placement: .navigationBarTrailing) {
                    Button("power_cancel") { showServers = false }
                }
            }
        }
    }

    /* ----------------------------------------------------------- settings */
    private var settingsScreen: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 12) {
                Text("settings_title").font(.title2.bold()).foregroundColor(.white)
                VStack(alignment: .leading, spacing: 10) {
                    Text("settings_connection").font(.system(size: 15, weight: .bold)).foregroundColor(.white)
                    Text("port").font(.system(size: 12)).foregroundColor(muted)
                    TextField("1080", text: $port)
                        .keyboardType(.numberPad).textFieldStyle(.roundedBorder).disabled(running)
                        .accessibilityIdentifier("port_entry")
                    Text("settings_speed").font(.system(size: 14, weight: .semibold)).foregroundColor(.white)
                    Text("settings_speed_hint").font(.system(size: 11)).foregroundColor(dim)
                }
                .frame(maxWidth: .infinity, alignment: .leading)
                .padding(16).background(cardColour, in: RoundedRectangle(cornerRadius: 20))
            }
            .padding(18)
        }
    }

    /* --------------------------------------------------------------- help */
    private var helpScreen: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 10) {
                Text("help_title").font(.title2.bold()).foregroundColor(.white)
                ForEach(helpSteps, id: \.title) { step in
                    VStack(alignment: .leading, spacing: 4) {
                        Text(LocalizedStringKey(step.title)).font(.system(size: 14, weight: .bold))
                            .foregroundColor(accentSoft)
                        Text(LocalizedStringKey(step.body)).font(.system(size: 12)).foregroundColor(muted)
                    }
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .padding(16).background(cardColour, in: RoundedRectangle(cornerRadius: 20))
                }
            }
            .padding(18)
        }
    }

    private var helpSteps: [(title: String, body: String)] {
        [("help_step1_title", "help_step1"), ("help_step2_title", "help_step2"),
         ("help_step3_title", "help_step3"), ("help_step4_title", "help_step4"),
         ("help_limits_title", "help_limits")]
    }

    /* ------------------------------------------------------------ actions */
    private func choose(_ server: Server) {
        selected = server
        serverKey = server.id
        message = NSLocalizedString("flash_selected", comment: "")
    }

    private func measureAll() {
        for index in catalogue.indices {
            let server = catalogue[index]
            Task {
                let ping = await server.measure()
                await MainActor.run {
                    if let position = catalogue.firstIndex(where: { $0.id == server.id }) {
                        catalogue[position].ping = ping
                    }
                }
            }
        }
    }

    private func toggle() {
        if running { stop(); return }
        guard let value = Int(port), (1...65535).contains(value) else {
            message = NSLocalizedString("flash_invalid_port", comment: "")
            return
        }
        let relayHost = selected?.host ?? ""
        let relayPort = selected?.port ?? 0
        let result = relayHost.withCString { pointer in
            tw_proxy_start_ex(Int32(value), 0, pointer, Int32(relayPort))
        }
        if result == 0 {
            running = true
            activePort = value
            startedAt = Date()
            lastSample = Date()
            lastBytes = 0
            message = ""
        } else {
            running = false
            activePort = 0
            message = String(format: NSLocalizedString("status_error", comment: ""), result)
        }
    }

    private func stop() {
        tw_proxy_stop()
        running = false
        activePort = 0
        startedAt = nil
        speedKB = 0
        message = ""
    }

    private func copyAddress() {
        guard running, activePort > 0 else {
            message = NSLocalizedString("flash_not_running", comment: "")
            return
        }
        UIPasteboard.general.string = "127.0.0.1:\(activePort)"
        message = NSLocalizedString("flash_copied", comment: "")
    }

    private func sample() {
        guard running else { return }
        let now = Date()
        let bytes = Int(tw_proxy_bytes_sent() + tw_proxy_bytes_received())
        if lastBytes > 0, now.timeIntervalSince(lastSample) > 0 {
            speedKB = Double(max(0, bytes - lastBytes)) / now.timeIntervalSince(lastSample) / 1024
        }
        lastSample = now
        lastBytes = bytes
    }

    private var elapsed: String {
        guard let start = startedAt else { return "00:00:00" }
        let seconds = max(0, Int(Date().timeIntervalSince(start)))
        return String(format: "%02d:%02d:%02d", seconds / 3600, (seconds % 3600) / 60, seconds % 60)
    }

    private var speedText: String {
        speedKB >= 1024 ? String(format: "%.1f МБ/с", speedKB / 1024)
                        : String(format: "%.0f КБ/с", speedKB)
    }

    private func pingText(_ ping: Int) -> String { ping < 0 ? "—" : "\(ping) ms" }

    private func pingColour(_ ping: Int) -> Color {
        if ping < 0 { return dim }
        if ping < 90 { return green }
        return ping < 200 ? Color(red: 255/255, green: 199/255, blue: 102/255)
                          : Color(red: 255/255, green: 107/255, blue: 157/255)
    }
}

/// Small glassy pill used for the secondary buttons.
struct PillButton: ButtonStyle {
    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .font(.system(size: 14, weight: .semibold))
            .padding(.horizontal, 16).padding(.vertical, 11)
            .frame(maxWidth: .infinity)
            .foregroundColor(.white)
            .background(RoundedRectangle(cornerRadius: 14)
                .fill(Color(red: 45 / 255, green: 10 / 255, blue: 82 / 255)))
            .overlay(RoundedRectangle(cornerRadius: 14)
                .stroke(Color(red: 60 / 255, green: 9 / 255, blue: 108 / 255), lineWidth: 1))
            .scaleEffect(configuration.isPressed ? 0.97 : 1)
            .animation(.spring(response: 0.3, dampingFraction: 0.7), value: configuration.isPressed)
    }
}
