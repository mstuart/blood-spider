//! Offline readers share one command and reply format per mode, including sessions.
use super::{decode_page, Article, Collection, MarkdownSession, Page, ProseSession, Spider};
use serde::de::DeserializeOwned;
use std::{io, process::Command};

/// Offline readers with a higher HTML limit. See [`Spider::large_file`].
#[derive(Debug, Clone, Copy)]
pub struct LargeFile<'a>(&'a Spider);

impl Spider {
    /// Allow HTML above 2 MiB for these readers only. Each JSON-encoded page
    /// must still fit in 4 MiB, including quotes and escape sequences.
    ///
    /// ```no_run
    /// use blood_spider::Spider;
    /// let html = std::fs::read_to_string("saved.html")?;
    /// let text = Spider::default().large_file().prose(&html)?;
    /// # Ok::<(), std::io::Error>(())
    /// ```
    pub fn large_file(&self) -> LargeFile<'_> {
        LargeFile(self)
    }
}

#[derive(Clone, Copy)]
pub(super) struct Reader {
    pub mode: &'static str,
    pub key: &'static str,
    flag: Option<&'static str>,
}

const ARTICLE: Reader = Reader {
    mode: "article",
    key: "article",
    flag: None,
};
const COLLECTION: Reader = Reader {
    mode: "collection",
    key: "collection",
    flag: None,
};
const FILTERED: Reader = Reader {
    flag: Some("--filter-controls"),
    ..COLLECTION
};
const MARKDOWN: Reader = Reader {
    mode: "markdown",
    key: "markdown",
    flag: None,
};
const MAIN: Reader = Reader {
    flag: Some("--main"),
    ..MARKDOWN
};
const FOCUS: Reader = Reader {
    flag: Some("--focus"),
    ..MARKDOWN
};
const PROSE: Reader = Reader {
    mode: "prose",
    key: "text",
    flag: None,
};
const PROSE_MARKDOWN: Reader = Reader {
    mode: "prose",
    key: "markdown",
    flag: Some("--markdown"),
};

impl Reader {
    pub fn command(self, spider: &Spider, large: bool) -> Command {
        let mut command = Command::new(&spider.binary);
        command.args(["batch", self.mode]).args(self.flag);
        if large {
            command.arg("--large-file");
        }
        command
    }

    fn read<T: DeserializeOwned>(
        self,
        spider: &Spider,
        large: bool,
        pages: &[&str],
    ) -> io::Result<Vec<Page<T>>> {
        spider.run(pages, self.mode, self.command(spider, large), |line| {
            decode_page(line, self.key)
        })
    }
}

// Keep the same typed single-page, batch and session methods on both sizes.
// A separate view preserves existing Spider struct literals and prevents
// sending --large-file to selectors, extraction, or live crawls.
macro_rules! reader {
    ($(#[$doc:meta])* $single:ident, $many:ident, $result:ty, $reader:ident) => {
        $(#[$doc])*
        pub fn $single(&self, html: &str) -> io::Result<$result> {
            self.$many(&[html])?.remove(0).into_value()
        }

        /// Read pages in order, preserving empty bodies and page errors.
        pub fn $many(&self, pages: &[&str]) -> io::Result<Vec<Page<$result>>> {
            let (spider, large) = self.reader_settings();
            $reader.read(spider, large, pages)
        }
    };
}

macro_rules! reader_methods {
    () => {
        reader!(
            /// Read article metadata and plain text.
            article, article_many, Article, ARTICLE
        );
        reader!(
            /// Read entries from a list or directory.
            collection, collection_many, Collection, COLLECTION
        );
        reader!(
            /// Omit likely menus, filters and action links.
            collection_filtered, collection_filtered_many, Collection, FILTERED
        );
        reader!(
            /// Convert the full page to Markdown.
            markdown, markdown_many, String, MARKDOWN
        );
        reader!(
            /// Return Markdown without likely navigation and other surrounding content.
            ///
            /// ```
            /// use blood_spider::Spider;
            /// assert_eq!(Spider::default().markdown_main("<nav>Home</nav>")?, "");
            /// # Ok::<(), std::io::Error>(())
            /// ```
            markdown_main, markdown_main_many, String, MAIN
        );
        reader!(
            /// Render Markdown from blocks selected by Spider's experimental layout model.
            markdown_focus, markdown_focus_many, String, FOCUS
        );
        reader!(
            /// Read prose blocks as plain text separated by newlines.
            prose, prose_many, String, PROSE
        );
        reader!(
            /// Render the selected prose as Markdown.
            prose_markdown, prose_markdown_many, String, PROSE_MARKDOWN
        );

        /// Start an offline worker for full-page Markdown.
        pub fn markdown_session(&self) -> io::Result<MarkdownSession> {
            MarkdownSession::start(self.reader_settings(), MARKDOWN)
        }

        /// Start an offline worker for main-content Markdown.
        pub fn markdown_main_session(&self) -> io::Result<MarkdownSession> {
            MarkdownSession::start(self.reader_settings(), MAIN)
        }

        /// Start an offline Markdown worker that uses experimental `--focus` on every page.
        pub fn markdown_focus_session(&self) -> io::Result<MarkdownSession> {
            MarkdownSession::start(self.reader_settings(), FOCUS)
        }

        /// Start an offline worker for plain-text prose.
        pub fn prose_session(&self) -> io::Result<ProseSession> {
            ProseSession::start(self.reader_settings(), PROSE)
        }

        /// Start an offline worker for prose rendered as Markdown.
        pub fn prose_markdown_session(&self) -> io::Result<ProseSession> {
            ProseSession::start(self.reader_settings(), PROSE_MARKDOWN)
        }
    };
}

impl Spider {
    fn reader_settings(&self) -> (&Spider, bool) {
        (self, false)
    }
    reader_methods!();
}

impl LargeFile<'_> {
    fn reader_settings(&self) -> (&Spider, bool) {
        (self.0, true)
    }
    reader_methods!();
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn prose_rejects_malformed_replies() {
        for bad in [
            r#"{"ok":true,"markdown":"wrong format"}"#,
            r#"{"ok":true,"text":"one","markdown":"two"}"#,
            r#"{"ok":true,"text":"one","text":"two"}"#,
            r#"{"ok":true,"text":42}"#,
            r#"{"ok":true,"text":""}"#,
            r#"{"ok":false,"text":"nonempty"}"#,
            r#"{"ok":false,"text":"","error":"limit"}"#,
        ] {
            assert!(decode_page::<String>(bad, PROSE.key).is_none(), "{bad}");
        }
        assert!(
            decode_page::<String>(r#"{"ok":true,"text":"wrong format"}"#, PROSE_MARKDOWN.key)
                .is_none()
        );
    }

    #[test]
    fn large_file_flag_follows_the_mode_flag() {
        let spider = Spider::default();
        for (reader, flag) in [
            (PROSE_MARKDOWN, "--markdown"),
            (MAIN, "--main"),
            (FOCUS, "--focus"),
            (FILTERED, "--filter-controls"),
        ] {
            let cmd = reader.command(&spider, true);
            assert!(cmd
                .get_args()
                .eq(["batch", reader.mode, flag, "--large-file"]));
        }
    }
}
