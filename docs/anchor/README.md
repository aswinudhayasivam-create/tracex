# The first anchored dossier

`RX-01-dossier.json` is kept exactly as it was hashed on 23 December 2026. Its
SHA-256 is in Sepolia transaction
`0xda9a3d5973fa04d8bc2decb4835ad6ff568d0c91bcc57ad33e20f2d717c9c8c8`. Changing
one character would break that match, so its mistakes stay in it:

- **The Polygon numbers are wrong.** It says 93 candidate loops, 20 repeated and
  37 addresses. The corrected run gives 55, 1 and 3. See
  [`../polygon/`](../polygon/).
- **`window_minutes: 31` is one pass, not three.** The three passes run from 12
  to 20 November 2026 in the generated data.
- **`per_pass_inr` and `moved_total_inr` add up every hop.** The largest single
  hop is Rs 92,000.

- **The bank size is rounded.** It says 440 accounts and 2,600 transfers. The
  generated bank has 441 and 2,662.

The anchor proves the file is unchanged. It does not prove the file is right.
Newer dossiers are version 2, without the Polygon numbers.
