import SwiftUI
import AgentProviders
import RingCore

private extension View {
    func smallLabel() -> some View {
        font(.system(size: 11, weight: .semibold)).tracking(0.5).foregroundStyle(Ink.dim)
    }
    func surface(_ spacing: CGFloat = 18) -> some View {
        padding(spacing)
            .background(RoundedRectangle(cornerRadius: 16).fill(Ink.layer))
            .overlay(RoundedRectangle(cornerRadius: 16).strokeBorder(Ink.line))
    }
}

private struct StatusDot: View {
    let phase: AgentPhase
    var body: some View {
        Circle().fill(Ink.color(phase)).frame(width: 7, height: 7)
            .shadow(color: Ink.color(phase).opacity(0.62), radius: 4)
    }
}

private struct DeviceButton: View {
    @ObservedObject var radio: RingBluetooth
    let action: () -> Void

    var body: some View {
        Button(action: action) {
            HStack(spacing: 11) {
                Image(systemName: "antenna.radiowaves.left.and.right")
                    .foregroundStyle(radio.connected ? Ink.mint : Ink.dim)
                VStack(alignment: .leading, spacing: 3) {
                    Text("实体光环").fontWeight(.medium)
                    Text(radio.status).foregroundStyle(Ink.dim).font(.caption).lineLimit(1)
                }
                Spacer()
                Image(systemName: "chevron.right").foregroundStyle(Ink.dim)
            }.contentShape(Rectangle())
        }.buttonStyle(.plain)
    }
}

private struct Sidebar: View {
    @ObservedObject var model: Console
    var body: some View {
        VStack(alignment: .leading, spacing: 20) {
            HStack(spacing: 12) {
                RingMark()
                VStack(alignment: .leading, spacing: 2) {
                    Text("Light Ring").font(.system(size: 19, weight: .semibold, design: .rounded))
                    Text("COMPANION    /    \(AppInfo.version)").font(.system(size: 9, design: .monospaced)).foregroundStyle(Ink.dim)
                }
            }.padding(.top, 6)
            Picker("数据源", selection: Binding(get: { model.live }, set: { live in
                if live && !model.live { model.askConnect = true }
                if !live && model.live { model.disconnect() }
            })) {
                Text("离线示例").tag(false)
                Text("本机 Codex").tag(true)
            }.pickerStyle(.segmented).labelsHidden().disabled(model.sending)
            HStack {
                Text("会话  /  \(model.shelf.sessions.count)" + (model.monitorOnly ? "  ·  只读" : "")).smallLabel()
                Spacer()
                Button { model.next() } label: { Image(systemName: "arrow.down.to.line.compact") }
                    .buttonStyle(.plain).help("切换到下一个会话 ⌘J").keyboardShortcut("j")
                    .disabled(model.shelf.sessions.isEmpty)
            }
            ScrollView {
                VStack(spacing: 6) {
                    if model.shelf.sessions.isEmpty {
                        Text("在电脑上打开 Codex，然后查看接入状态。")
                            .foregroundStyle(Ink.dim).font(.callout).frame(maxWidth: .infinity, alignment: .leading)
                    }
                    ForEach(model.shelf.sessions, id: \.key) { session in
                        let chosen = model.shelf.selection == session.key
                        Button { model.select(session.key) } label: {
                            VStack(alignment: .leading, spacing: 7) {
                                HStack(spacing: 7) {
                                    StatusDot(phase: session.phase)
                                    Text(session.label).font(.system(size: 14, weight: .semibold))
                                        .lineLimit(1).truncationMode(.middle)
                                    Spacer()
                                    if chosen { Image(systemName: "waveform").foregroundStyle(Ink.mint) }
                                }
                                HStack(spacing: 3) {
                                    Text(session.provider.title)
                                    Spacer()
                                    Text(session.phase.title)
                                }.font(.system(size: 11)).foregroundStyle(Ink.dim).lineLimit(1)
                                if model.live {
                                    HStack(spacing: 4) {
                                        Text("\(session.key.suffix) · \(session.source.label)")
                                        if model.quotaUnlinked(session) {
                                            Spacer(minLength: 0)
                                            Text("额度未关联").fixedSize()
                                        }
                                    }.font(.system(size: 10, design: .monospaced)).foregroundStyle(Ink.dim).lineLimit(1)
                                }
                            }.padding(12)
                                .background(RoundedRectangle(cornerRadius: 11).fill(chosen ? Ink.mint.opacity(0.09) : .clear))
                                .overlay(RoundedRectangle(cornerRadius: 11).strokeBorder(chosen ? Ink.mint.opacity(0.34) : .clear))
                                .contentShape(Rectangle())
                        }.buttonStyle(.plain).help("\(session.provider.title) · \(session.key.suffix)")
                    }
                }
            }.scrollIndicators(.hidden)
            if model.live {
                ForEach(model.diagnostics, id: \.self) { note in
                    Text(note).font(.caption).foregroundStyle(Ink.dim).fixedSize(horizontal: false, vertical: true)
                }
            }
            Divider()
            DeviceButton(radio: model.bluetooth) { model.showDevices = true }
            Button { model.showHelp = true } label: { Label("接入与按键说明", systemImage: "questionmark.circle") }
                .foregroundStyle(Ink.dim).buttonStyle(.plain)
        }
        .padding(.horizontal, 20).padding(.vertical, 24)
        .frame(width: 240).background(Ink.paper)
    }
}

private struct Meter: View {
    let ring: String
    let color: Color
    let item: QuotaWindow?
    let dots: Int
    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            HStack(alignment: .firstTextBaseline) {
                Text(ring).font(.system(size: 12, weight: .medium))
                if let item { Text(item.label).font(.caption).foregroundStyle(Ink.dim) }
                Spacer()
                Text(item?.percent ?? "未知")
                    .font(.system(size: 20, weight: .semibold, design: .rounded)).monospacedDigit()
                    .foregroundStyle(item == nil ? Ink.dim : color)
            }
            let count = item.map { $0.remaining == 0 ? 0 : max(1, ($0.remaining * dots + 50) / 100) } ?? 0
            HStack(spacing: 2) {
                ForEach(0..<dots, id: \.self) { i in
                    RoundedRectangle(cornerRadius: 1.4).fill(i < count ? color : Color.white.opacity(0.1))
                }
            }.frame(height: 10)
            Group {
                if let time = item?.resetsAt {
                    Text("重置于 \(time.formatted(.dateTime.month().day().hour().minute()))")
                } else { Text(item == nil ? "无有效窗口" : "未提供重置时间") }
            }.font(.system(size: 11)).foregroundStyle(Ink.dim)
        }
    }
}

private struct QuotaCard: View {
    @ObservedObject var model: Console
    var body: some View {
        let quota = model.selected?.quota?.valid(at: Date())
        VStack(alignment: .leading, spacing: 13) {
            HStack {
                Text("会员剩余额度").font(.system(size: 14, weight: .semibold))
                Spacer()
                if !model.live { Text("模拟").smallLabel() }
                else if let quota { Text(quota.observedAt.formatted(date: .omitted, time: .standard)).smallLabel() }
            }
            Meter(ring: "外圈", color: Ink.mint, item: quota?.short, dots: 36)
            Meter(ring: "中圈", color: Ink.violet, item: quota?.weekly, dots: 24)
            Button {
                if model.showingQuota { model.restore() } else { model.query() }
            } label: {
                HStack {
                    Image(systemName: model.showingQuota ? "arrow.uturn.backward" : "gauge.with.dots.needle.50percent")
                    Text(model.requesting ? "正在读取…" : (model.showingQuota ? "返回会话状态" : "查询并点亮额度"))
                }.frame(maxWidth: .infinity).frame(height: 29)
                .background(RoundedRectangle(cornerRadius: 9).fill(Ink.mint.opacity(0.12))).foregroundStyle(Ink.mint)
            }.buttonStyle(.plain).keyboardShortcut("k")
                .disabled(model.selected == nil || model.requesting || model.onAir)
        }.surface()
    }
}

private struct Playback: View {
    @ObservedObject var model: Console
    var body: some View {
        VStack(alignment: .leading, spacing: 11) {
            HStack {
                Text(model.live ? "会话操作" : "灯效联调").font(.system(size: 14, weight: .semibold))
                Spacer()
                if !model.live {
                    Menu {
                        ForEach(UInt8(0)...UInt8(8), id: \.self) { raw in
                            if let phase = AgentPhase(rawValue: raw) {
                                Button(phase.title) { model.setExample(phase) }
                            }
                        }
                    } label: { Text("切换状态") }
                    .fixedSize()
                }
            }
            if model.live {
                HStack {
                    Button(model.taskLink == nil ? "关联自检进度" : "查看自检关联") { model.attachTests() }
                        .disabled(model.selected == nil || model.onAir)
                    Spacer()
                    Text(model.selected?.canSend == true ? "需确认投递" : "只读会话").foregroundStyle(Ink.dim).font(.callout)
                }
            } else {
                HStack {
                    let retry = model.replay?.stage == .retryPrompt
                    if model.taskLink == nil {
                        Button { model.play(retry: retry) } label: {
                            Label(retry ? "重试" : "示例回放", systemImage: retry ? "arrow.clockwise" : "play.fill")
                        }.disabled(model.onAir)
                    }
                    Button(model.taskLink == nil ? "关联自检" : "查看自检关联") {
                        model.attachTests()
                    }.disabled(model.onAir)
                    Spacer()
                    if let p = model.progress { Text("\(p.done) / \(p.total)").monospacedDigit().foregroundStyle(Ink.blue) }
                }
            }
            HStack {
                Text("虚拟灯电流上限").foregroundStyle(Ink.dim).font(.caption)
                Spacer()
                Picker("预览限流", selection: $model.cap) {
                    ForEach([0, 10, 15, 20, 30, 100] as [UInt32], id: \.self) { n in Text("\(n) mA").tag(n) }
                }.labelsHidden().fixedSize()
            }
        }.surface(16)
    }
}

private struct VoiceDock: View {
    @ObservedObject var model: Console
    var body: some View {
        VStack(alignment: .leading, spacing: 11) {
            HStack(spacing: 12) {
                Image(systemName: model.receivingAudio ? "waveform" : model.onAir ? "mic" : "keyboard")
                    .font(.system(size: 15)).foregroundStyle(model.receivingAudio ? Ink.mint : Ink.dim)
                TextField(model.live ? "输入指令，投递前会显示目标和全文" : "输入 Run the tests、Quota 或 Status",
                          text: $model.text)
                    .textFieldStyle(.plain).font(.system(size: 14)).onSubmit { model.process() }
                    .disabled(model.onAir || model.sending)
                Button { model.process() } label: {
                    Image(systemName: "arrow.up.circle.fill").font(.system(size: 26)).foregroundStyle(Ink.mint)
                }.buttonStyle(.plain).disabled(model.text.isEmpty || model.onAir || model.sending)
                    .help("处理输入或预览草稿")
            }
            Divider()
            HStack(spacing: 12) {
                Button { model.toggleVoice() } label: {
                    Label(model.authorizing ? "正在授权…" : (model.ready ? "关闭语音" : "启用本机听写"),
                          systemImage: model.ready ? "mic.fill" : "mic")
                }.disabled(model.authorizing)
                Picker("语音语言", selection: $model.language) {
                    ForEach(SpeechLanguage.allCases, id: \.self) { lang in Text(lang.label).tag(lang) }
                }.fixedSize().labelsHidden().disabled(model.onAir)
                Spacer()
                Toggle("电脑播报", isOn: $model.speakBack).disabled(model.onAir)
                if model.onAir {
                    Button("取消") { model.cancelSpeech() }.keyboardShortcut(.cancelAction)
                }
            }.font(.callout)
        }.surface(15)
    }
}

struct Dashboard: View {
    @ObservedObject var model: Console
    var pausedAt: UInt32?
    var body: some View {
        HStack(spacing: 0) {
            Sidebar(model: model)
            Rectangle().fill(Ink.line).frame(width: 1)
            VStack(alignment: .leading, spacing: 16) {
                HStack {
                    VStack(alignment: .leading, spacing: 6) {
                        Text(model.selected.map { "\($0.provider.title)   /   \($0.key.suffix)" } ?? "Light Ring")
                            .font(.system(size: 12, weight: .medium, design: .monospaced)).foregroundStyle(Ink.dim)
                        Text(model.selected?.label ?? "选择会话").font(.system(size: 26, weight: .semibold))
                            .lineLimit(1).truncationMode(.middle)
                    }
                    Spacer()
                    let state = model.selected?.phase ?? .unknown
                    HStack(spacing: 8) {
                        StatusDot(phase: state)
                        Text(state.title).font(.system(size: 13, weight: .medium))
                    }.foregroundStyle(Ink.color(state)).padding(.horizontal, 14).padding(.vertical, 8)
                        .background(Capsule().fill(Ink.color(state).opacity(0.12)))
                }
                HStack(spacing: 24) {
                    VStack(spacing: 8) {
                        VirtualRing(model: model, pausedAt: pausedAt)
                            .frame(maxWidth: 440, maxHeight: 440)
                        Text("单击切会话   ·   双击查额度   ·   按住说话")
                            .font(.system(size: 11, weight: .medium)).foregroundStyle(Ink.dim)
                    }.frame(maxWidth: .infinity)
                    VStack(spacing: 12) {
                        QuotaCard(model: model)
                        Playback(model: model)
                    }.frame(width: 267)
                }.frame(maxHeight: .infinity)
                HStack(spacing: 9) {
                    Image(systemName: model.receivingAudio ? "waveform" : "info.circle")
                        .foregroundStyle(model.onAir && !model.receivingAudio ? Ink.dim : Ink.mint)
                    Text(model.hint).font(.system(size: 12)).foregroundStyle(Ink.dim).lineLimit(2)
                }.frame(height: 27)
                VoiceDock(model: model)
            }.padding(.horizontal, 30).padding(.vertical, 24)
        }
        .frame(minWidth: 955, minHeight: 662)
        .background(Ink.ground).foregroundStyle(Color(white: 0.94)).tint(Ink.mint)
        .preferredColorScheme(.dark)
    }
}
