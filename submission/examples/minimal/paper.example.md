# Example — synthetic manuscript (NOT a real paper)

This file exists only to show the interface of the paper-deck skill. It is a
synthetic manuscript written for the example; it contains no real experiment,
no real citation and no real result. The numbers below are illustrative and
must not be quoted as findings.

Page 1
Title: A Synthetic Study of Deterministic Note Extraction

Authors: Example Author, Second Author
Affiliation: Example Institute

Abstract

We present a synthetic manuscript whose only purpose is to demonstrate how a
paper is turned into an editable deck with page-level evidence. The example
reports no measurement: every quantity in it is invented to exercise the
extractor, and the extractor is expected to keep the page anchors stable.

1 Introduction

Reading a paper and writing a slide deck are usually done twice, and the second
pass silently loses the link back to the source. This synthetic study asks
whether a rule-based extractor can keep that link while producing a deck that
stays editable. The question is deliberately small: one manuscript, one deck,
one evidence file.

Page 2
2 Method

The method has three steps. First, the text layer of each page is read in page
order, so that every later statement can be attributed to a page. Second, the
manuscript is segmented at numbered headings, and a section owns only the lines
between its heading and the next heading of the same level. Third, candidate
note sentences are ranked by a fixed rule and copied verbatim, never rewritten.

3 Results

On the synthetic manuscript, the extractor attributed 9 of 9 note lines to a
page, and 7 of them to a section heading. The remaining two came from the
abstract, which carries no numbered heading. Runtime was below one second on a
two-page input, which is the only performance claim this example makes.

Page 3
4 Limitations

The extractor does not read figures, tables or equations, so a claim that lives
only inside a table is not captured. Section detection depends on headings being
recoverable from the text layer; a scanned manuscript needs OCR first. These
limits are reported in result.json rather than hidden, because a note that
cannot be verified is worse than a gap that is declared.

5 Conclusion

A deterministic extraction pass is enough to produce a first deck whose claims
point back to a page. The example stops there; improving the prose, merging
sections and adding figures remain human work, and the deck is editable so that
this work can happen in place.
