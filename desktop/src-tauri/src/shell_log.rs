//! Recent sidecar / shell stderr lines for startup failures before the API is up.

use std::collections::VecDeque;
use std::sync::{Arc, Mutex};

const MAX_LINES: usize = 500;

#[derive(Clone, Default)]
pub struct ShellLogBuffer {
    lines: Arc<Mutex<VecDeque<String>>>,
}

impl ShellLogBuffer {
    pub fn push_line(&self, line: String) {
        let trimmed = line.trim_end();
        if trimmed.is_empty() {
            return;
        }
        if let Ok(mut guard) = self.lines.lock() {
            if guard.len() >= MAX_LINES {
                guard.pop_front();
            }
            guard.push_back(trimmed.to_string());
        }
    }

    pub fn tail(&self, limit: usize) -> Vec<String> {
        let limit = limit.min(MAX_LINES);
        self.lines
            .lock()
            .map(|guard| guard.iter().rev().take(limit).cloned().collect::<Vec<_>>())
            .unwrap_or_default()
            .into_iter()
            .rev()
            .collect()
    }
}

/// Read stderr from the sidecar: append to disk and the in-memory buffer.
pub fn drain_stderr_to_log(
    reader: impl std::io::Read + Send + 'static,
    log_file: Option<std::path::PathBuf>,
    buffer: ShellLogBuffer,
) {
    std::thread::spawn(move || {
        use std::io::{BufRead, BufReader, Write};
        let mut file = log_file.and_then(|path| {
            if let Some(parent) = path.parent() {
                let _ = std::fs::create_dir_all(parent);
            }
            std::fs::OpenOptions::new()
                .create(true)
                .append(true)
                .open(path)
                .ok()
        });
        let lines = BufReader::new(reader).lines();
        for line in lines.map_while(Result::ok) {
            buffer.push_line(line.clone());
            if let Some(f) = file.as_mut() {
                let _ = writeln!(f, "{line}");
            }
        }
    });
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn tail_keeps_order_and_cap() {
        let buf = ShellLogBuffer::default();
        for i in 0..600 {
            buf.push_line(format!("line {i}"));
        }
        let tail = buf.tail(10);
        assert_eq!(tail.len(), 10);
        assert_eq!(tail[0], "line 590");
        assert_eq!(tail[9], "line 599");
    }
}
