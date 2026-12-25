import SwiftUI

struct ContentView: View {
    @State private var reloadToken = UUID()
    @State private var loadFailed = false

    var body: some View {
        ZStack {
            WebView(reloadToken: reloadToken, loadFailed: $loadFailed)
                .ignoresSafeArea(.container, edges: .bottom)

            if loadFailed {
                VStack(spacing: 16) {
                    Image(systemName: "wifi.exclamationmark")
                        .font(.system(size: 42, weight: .semibold))
                        .foregroundStyle(.tint)
                    Text("تعذر تحميل TempMail Pro")
                        .font(.headline)
                    Text("تحقق من الاتصال بالإنترنت ثم أعد المحاولة.")
                        .font(.subheadline)
                        .foregroundStyle(.secondary)
                        .multilineTextAlignment(.center)
                    Button("إعادة المحاولة") {
                        loadFailed = false
                        reloadToken = UUID()
                    }
                    .buttonStyle(.borderedProminent)
                }
                .padding(28)
                .background(.regularMaterial, in: RoundedRectangle(cornerRadius: 24))
                .padding(24)
            }
        }
    }
}
