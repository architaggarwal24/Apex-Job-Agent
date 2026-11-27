fn main() {
    // Built into the app (see engine.rs): rebuild when they change.
    println!("cargo:rerun-if-env-changed=APEX_CLOUD_URL");
    println!("cargo:rerun-if-env-changed=APEX_CLOUD_ANON_KEY");
    tauri_build::build()
}
