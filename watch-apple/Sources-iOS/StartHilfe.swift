import SwiftUI
import UniformTypeIdentifiers

/// Starthilfe im Leerzustand (web StartHelp.tsx, 01.08.2026; iOS 25.12.2026): angemeldet, aber noch keine Session — auf Home und in
/// der Sessions-Liste dieselbe Karte. „Uhr einrichten" oeffnet die Anleitung, „Datei importieren" den Import direkt hier.
struct StartHilfe: View {
    let lang: String
    /// Nach einem Import die Liste dahinter neu laden.
    let nachher: () async -> Void
    @State private var anleitung = false
    @State private var waehler = false
    @State private var laeuft = false
    @State private var fortschritt = ""
    @State private var meldung: String?
    @StateObject private var ersetzenFrage = ErsetzenFrage()

    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            Text(Loc.t("phome.emptyTitle", lang)).font(.headline)
            Text(Loc.t("phome.emptyBody", lang)).foregroundStyle(.secondary)
            knoepfe
            if laeuft { ProgressView(fortschritt) }
        }
        .padding(16)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(Color(.secondarySystemBackground), in: RoundedRectangle(cornerRadius: 12))
        .sheet(isPresented: $anleitung) { anleitungSheet }
        .fileImporter(isPresented: $waehler, allowedContentTypes: [.data], allowsMultipleSelection: true) { ergebnis in
            if case .success(let urls) = ergebnis { importiere(urls) }
        }
        .alert(Loc.t("import.title", lang), isPresented: meldungAktiv) {
            Button(Loc.t("common.close", lang)) { meldung = nil }
        } message: {
            Text(meldung ?? "")
        }
        .ersetzenFrageAlert(ersetzenFrage, lang: lang)
    }

    private var knoepfe: some View {
        VStack(alignment: .leading, spacing: 8) {
            Button(Loc.t("phome.emptyCtaWatch", lang)) { anleitung = true }.buttonStyle(.borderedProminent)
            Button(Loc.t("phome.emptyCtaImport", lang)) { waehler = true }.buttonStyle(.bordered).disabled(laeuft)
        }
    }

    private var anleitungSheet: some View {
        NavigationStack {
            GuideView()
                .toolbar {
                    ToolbarItem(placement: .cancellationAction) {
                        Button(Loc.t("common.close", lang)) { anleitung = false }
                    }
                }
        }
    }

    private var meldungAktiv: Binding<Bool> {
        Binding(get: { meldung != nil }, set: { if !$0 { meldung = nil } })
    }

    private func importiere(_ urls: [URL]) {
        guard !urls.isEmpty else { return }
        laeuft = true
        Task { @MainActor in
            let (text, letzte) = await dateienImportieren(urls, lang: lang, fortschritt: { fortschritt = $0 },
                                                          frage: { await ersetzenFrage.fragen($0) })
            fortschritt = ""
            laeuft = false
            if let text { meldung = text }
            if letzte != nil { await nachher() }
        }
    }
}
