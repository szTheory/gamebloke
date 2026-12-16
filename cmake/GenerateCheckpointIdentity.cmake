# A fresh build gets a new identity. The tracked output keeps it stable
# through no-op builds. Relevant source and configuration edits regenerate it.
file(SHA256 "${INPUT}" inputs_digest)
string(RANDOM LENGTH 64 ALPHABET "0123456789abcdef" build_nonce)
string(SHA256 identity "gamebloke-checkpoint-v1|${inputs_digest}|${build_nonce}")
file(WRITE "${OUTPUT}.tmp"
  "#define GBL_CHECKPOINT_BUILD_IDENTITY \"${identity}\"\n")
file(RENAME "${OUTPUT}.tmp" "${OUTPUT}")
