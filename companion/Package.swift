// swift-tools-version: 6.0
import PackageDescription

let package = Package(
    name: "LightRing",
    platforms: [.macOS(.v14)],
    products: [.executable(name: "LightRing", targets: ["Companion"])],
    targets: [
        .target(name: "AgentProviders"),
        .target(name: "RingEngine", cSettings: [.headerSearchPath("internal")]),
        .target(name: "RingCore", dependencies: ["AgentProviders", "RingEngine"]),
        .executableTarget(name: "Companion", dependencies: ["RingCore", "AgentProviders"]),
        .executableTarget(name: "RingProbe", dependencies: ["AgentProviders"]),
        .testTarget(name: "RingCoreTests", dependencies: ["RingCore", "AgentProviders", "RingEngine"]),
        .testTarget(name: "CompanionTests", dependencies: ["Companion", "RingCore", "AgentProviders", "RingEngine"]),
        .testTarget(name: "AgentProvidersTests", dependencies: ["AgentProviders"]),
    ],
    swiftLanguageModes: [.v5]
)
