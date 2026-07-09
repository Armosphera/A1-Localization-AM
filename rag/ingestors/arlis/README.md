# ARLIS ingestor specification

Initial implementation must be conservative:

1. fetch source page only from approved URLs;
2. store full raw HTML/PDF hash;
3. extract act metadata;
4. split by article/point/paragraph;
5. keep Armenian original text;
6. optionally attach Russian/English official translations when available;
7. mark status such as active/passive/repealed;
8. never answer legal questions from stale chunks without warning.
