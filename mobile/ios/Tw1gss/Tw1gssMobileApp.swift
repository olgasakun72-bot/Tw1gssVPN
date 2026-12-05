import SwiftUI
import UIKit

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
    @State private var petImage = "Twigs"
    @State private var petReaction = "pet_hello"
    @State private var running = false
    @State private var activePort = 0
    @State private var copied = false
    @State private var status = NSLocalizedString("status_off", comment: "")
    // Violet palette shared with the desktop app (#10002b … #e0aaff).
    private let background = Color(red: 16/255, green: 0/255, blue: 43/255)
    private let card = Color(red: 36/255, green: 0/255, blue: 70/255)
    private let mint = Color(red: 199/255, green: 125/255, blue: 255/255)
    private let muted = Color(red: 185/255, green: 163/255, blue: 214/255)

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 16) {
                Text("title").font(.title.bold()).foregroundColor(.white)
                Text("subtitle").font(.caption.bold()).foregroundColor(mint)
                Text("notice").font(.body).foregroundColor(muted)
                VStack(alignment: .leading, spacing: 14) {
                    Text(status).font(.headline).foregroundColor(mint)
                    Text("port").font(.subheadline).foregroundColor(muted)
                    TextField("1080", text: $port)
                        .keyboardType(.numberPad).textFieldStyle(.roundedBorder).disabled(running)
                    Toggle("split", isOn: $split).disabled(running)
                        .foregroundColor(.white).tint(mint)
                    Button { toggle() } label: {
                        if running { Text("stop") } else { Text("start") }
                    }
                    .buttonStyle(.borderedProminent).tint(mint).foregroundColor(background)
                    Button {
                        guard running, activePort > 0 else { return }
                        UIPasteboard.general.string = "127.0.0.1:\(activePort)"
                        copied = true
                    } label: {
                        if copied { Text("copied") } else { Text("copy_address") }
                    }
                    .buttonStyle(.bordered).tint(mint).disabled(!running)
                }
                .frame(maxWidth: .infinity, alignment: .leading)
                .padding(20).background(card, in: RoundedRectangle(cornerRadius: 18))
                Text("limits").font(.footnote).foregroundColor(muted)
                VStack(alignment: .leading, spacing: 12) {
                    Text("pet_title").font(.title2.bold()).foregroundColor(.white)
                    Image(petImage).resizable().scaledToFit().frame(width: 110, height: 110)
                        .accessibilityLabel(Text("pet_image"))
                    Text("pet_description").font(.footnote).foregroundColor(muted)
                    Text(LocalizedStringKey(petReaction)).foregroundColor(mint)
                    VStack(alignment: .leading, spacing: 8) {
                        Button("pet_feed") { react("TwigsHappy", "pet_fed") }
                        Button("pet_pet") { react("TwigsShy", "pet_petted") }
                        Button("pet_play") { react("TwigsExcited", "pet_played") }
                    }.buttonStyle(.bordered).tint(mint)
                }
                .frame(maxWidth: .infinity, alignment: .leading)
                .padding(20).background(card, in: RoundedRectangle(cornerRadius: 18))
            }
            .frame(maxWidth: 640, alignment: .leading)
            .padding(20)
        }
        .background(background.ignoresSafeArea())
        .onChange(of: scenePhase) { phase in
            if phase == .background { stop() }
        }
    }

    private func react(_ image: String, _ reaction: String) {
        petImage = image
        petReaction = reaction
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
            activePort = value
            copied = false
            status = String(format: NSLocalizedString("status_on", comment: ""), value)
        } else {
            running = false
            activePort = 0
            status = String(format: NSLocalizedString("status_error", comment: ""), result)
        }
    }

    private func stop() {
        tw_proxy_stop()
        running = false
        activePort = 0
        copied = false
        status = NSLocalizedString("status_off", comment: "")
    }
}
