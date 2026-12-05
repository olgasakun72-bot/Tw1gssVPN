import SwiftUI

@main
struct Tw1gssMobileApp: App {
    var body: some Scene {
        WindowGroup { ContentView() }
    }
}

struct ContentView: View {
    @Environment(\.scenePhase) private var scenePhase
    @AppStorage("port") private var port = "1080"
    @AppStorage("split") private var split = true
    @State private var running = false
    @State private var status = NSLocalizedString("status_off", comment: "")

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 16) {
                Image("Twigs").resizable().scaledToFit().frame(width: 110, height: 110)
                Text("title").font(.title.bold())
                Text("subtitle").font(.caption.bold()).foregroundColor(.green)
                Text("notice").font(.body)
                Text(status).font(.headline).foregroundColor(.green)
                Text("port").font(.subheadline)
                TextField("1080", text: $port)
                    .keyboardType(.numberPad).textFieldStyle(.roundedBorder).disabled(running)
                Toggle("split", isOn: $split).disabled(running)
                Button { toggle() } label: {
                    if running { Text("stop") } else { Text("start") }
                }
                .buttonStyle(.borderedProminent).tint(.green)
                Text("limits").font(.footnote).foregroundColor(.secondary)
            }
            .frame(maxWidth: .infinity, alignment: .leading)
            .padding(24)
        }
        .onChange(of: scenePhase) { phase in
            if phase == .background { stop() }
        }
    }

    private func toggle() {
        if running { stop(); return }
        guard let value = Int(port), (1...65535).contains(value) else {
            status = NSLocalizedString("invalid_port", comment: "")
            return
        }
        let result = tw_proxy_start(Int32(value), split ? 1 : 0)
        if result == 0 {
            running = true
            status = String(format: NSLocalizedString("status_on", comment: ""), value)
        } else {
            running = false
            status = String(format: NSLocalizedString("status_error", comment: ""), result)
        }
    }

    private func stop() {
        tw_proxy_stop()
        running = false
        status = NSLocalizedString("status_off", comment: "")
    }
}
