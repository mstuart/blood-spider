//! Offline JSON-LD reports from the native batch reader.
use super::{invalid, unique_fields, Spider};
use serde::Deserialize;
use serde_json::Value;
use std::{
    collections::{BTreeMap, BTreeSet},
    io::{self, Error, ErrorKind},
    process::Command,
};

/// An object located by a JSON Pointer within a one-based script number.
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct JsonLdItem {
    pub script: usize,
    pub pointer: String,
    #[serde(deserialize_with = "unique_fields")]
    pub value: BTreeMap<String, Value>,
}

/// One rejected script. Other scripts can still contribute matches.
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct JsonLdIssue {
    pub script: usize,
    pub reason: String,
}

#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct JsonLdReport {
    pub scripts: usize,
    pub items: Vec<JsonLdItem>,
    pub issues: Vec<JsonLdIssue>,
}

/// A report with no matches or rejected scripts needs review.
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum JsonLdPage {
    Ok(JsonLdReport),
    Review(JsonLdReport),
    Error(String),
}

fn valid<'a>(
    ok: bool,
    scripts: usize,
    items: impl ExactSizeIterator<Item = (usize, &'a str)>,
    issues: &[JsonLdIssue],
) -> bool {
    if ok != (items.len() > 0 && issues.is_empty()) {
        return false;
    }
    if scripts > 256 || items.len() > 10_000 || issues.len() > scripts {
        return false;
    }
    let mut previous = 0;
    let mut rejected = BTreeSet::new();
    for issue in issues {
        if issue.script <= previous
            || issue.script > scripts
            || !matches!(
                issue.reason.as_str(),
                "empty"
                    | "external"
                    | "invalid_json"
                    | "duplicate_key"
                    | "invalid_node"
                    | "invalid_type"
            )
        {
            return false;
        }
        previous = issue.script;
        rejected.insert(issue.script);
    }
    previous = 0;
    let mut seen = BTreeSet::new();
    for (script, pointer) in items {
        if script == 0
            || script > scripts
            || script < previous
            || rejected.contains(&script)
            || pointer.len() > 4096
            || (!pointer.is_empty() && !pointer.starts_with('/'))
            || pointer
                .split('~')
                .skip(1)
                .any(|part| !part.starts_with(['0', '1']))
            || !seen.insert((script, pointer))
        {
            return false;
        }
        previous = script;
    }
    true
}

pub(super) fn decode(line: &str) -> Option<(JsonLdPage, bool)> {
    #[derive(Deserialize)]
    #[serde(untagged, deny_unknown_fields)]
    enum Reply {
        Report { ok: bool, jsonld: JsonLdReport },
        Error { ok: bool, error: String },
    }
    match serde_json::from_str(line).ok()? {
        Reply::Error { ok: false, error } if !error.is_empty() => {
            Some((JsonLdPage::Error(error), false))
        }
        Reply::Report { ok, jsonld } => {
            let items = jsonld
                .items
                .iter()
                .map(|item| (item.script, item.pointer.as_str()));
            if !valid(ok, jsonld.scripts, items, &jsonld.issues) {
                return None;
            }
            let page = if ok {
                JsonLdPage::Ok(jsonld)
            } else {
                JsonLdPage::Review(jsonld)
            };
            Some((page, ok))
        }
        _ => None,
    }
}

// Deserialize the envelope directly. Serde's untagged enums first buffer
// numbers, which rejects valid exponents outside f64 even with IgnoredAny.
// Validate object shape and script metadata without converting leaf numbers.
pub(super) fn decode_line(line: &str) -> Option<(String, bool)> {
    #[derive(Deserialize)]
    #[serde(deny_unknown_fields)]
    struct Item {
        script: usize,
        pointer: String,
        #[serde(rename = "value", deserialize_with = "unique_fields")]
        _value: BTreeMap<String, serde::de::IgnoredAny>,
    }
    #[derive(Deserialize)]
    #[serde(deny_unknown_fields)]
    struct Report {
        scripts: usize,
        items: Vec<Item>,
        issues: Vec<JsonLdIssue>,
    }
    #[derive(Deserialize)]
    #[serde(deny_unknown_fields)]
    struct Reply {
        ok: bool,
        jsonld: Report,
    }
    #[derive(Deserialize)]
    #[serde(deny_unknown_fields)]
    struct Rejected {
        ok: bool,
        error: String,
    }
    if let Ok(Reply { ok, jsonld }) = serde_json::from_str(line) {
        let items = jsonld
            .items
            .iter()
            .map(|item| (item.script, item.pointer.as_str()));
        return valid(ok, jsonld.scripts, items, &jsonld.issues).then(|| (line.to_owned(), ok));
    }
    let Rejected { ok, error } = serde_json::from_str(line).ok()?;
    (!ok && !error.is_empty()).then(|| (line.to_owned(), false))
}

impl Spider {
    /// Return validated native reply envelopes without line endings.
    /// The original JSON text preserves every numeric token, including exponents.
    pub fn jsonld_lines(&self, pages: &[&str], type_name: Option<&str>) -> io::Result<Vec<String>> {
        self.run(
            pages,
            "jsonld",
            self.jsonld_command(type_name)?,
            decode_line,
        )
    }

    /// Read a report from each saved page. Use None for root objects and graph members.
    pub fn jsonld_many(
        &self,
        pages: &[&str],
        type_name: Option<&str>,
    ) -> io::Result<Vec<JsonLdPage>> {
        self.run(pages, "jsonld", self.jsonld_command(type_name)?, decode)
    }

    pub(super) fn jsonld_command(&self, type_name: Option<&str>) -> io::Result<Command> {
        let mut command = Command::new(&self.binary);
        command.args(["batch", "jsonld"]);
        if let Some(name) = type_name {
            if name.is_empty()
                || name.len() > 8192
                || name.trim() != name
                || name.starts_with("--")
                || name.contains('\0')
            {
                return Err(Error::new(ErrorKind::InvalidInput, "invalid JSON-LD type"));
            }
            command.args(["--type", name]);
        }
        Ok(command)
    }

    /// Read a single report, retaining any issues alongside the successful matches.
    pub fn jsonld(&self, html: &str, type_name: Option<&str>) -> io::Result<JsonLdReport> {
        self.jsonld_many(&[html], type_name)?.remove(0).into_report()
    }
}

impl JsonLdPage {
    pub(super) fn into_report(self) -> io::Result<JsonLdReport> {
        match self {
            JsonLdPage::Ok(report) | JsonLdPage::Review(report) => Ok(report),
            JsonLdPage::Error(reason) => {
                Err(invalid(format!("Spider rejected the page ({reason})")))
            }
        }
    }
}
