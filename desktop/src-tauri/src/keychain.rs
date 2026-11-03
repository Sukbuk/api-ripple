//! Optional OS keychain storage for BYOK API keys (v6 P6).
//!
//! Not wired yet: keys are read from `APIRIPPLE_ANTHROPIC_API_KEY` in the environment.
//! Future work: store the Anthropic key per-user via platform keychain APIs and inject at
//! sidecar spawn time without writing secrets to disk.

#[allow(dead_code)]
pub fn load_anthropic_api_key() -> Option<String> {
    None
}
