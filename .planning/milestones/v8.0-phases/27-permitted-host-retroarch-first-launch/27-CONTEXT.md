# Phase 27: Permitted-Host RetroArch First Launch

**Gathered:** 2026-12-01

<domain>
## Phase Boundary

Record the existing owner launch using the isolated Gamebloke setup and resolve APP-01 against both roadmap success criteria. Source changes, a second launch, commercial content, and hosted verification are outside this evidence capture.
</domain>

<decisions>
## Decisions

- **D-01:** Use the owner-designated macOS arm64 route and the already prepared single direct launch command. The owner prefers agent-managed preparation and a single launch action when human participation is required.
- **D-02:** Use the owner’s existing report and screenshot for presentation. Preserve the prior managed launch denial for agent actions.
- **D-03:** Limit the check to the project-generated BIOS-free diagnostic and the exact isolated install. Describe the audible sound as a qualitative observation. Commercial compatibility, audio timing or accuracy, and hardware behavior remain outside this milestone.
</decisions>

## Evidence supplied

- The owner selected a permitted macOS arm64 host, then reported seeing a green dot. Holding Right Arrow moved it to the right. Releasing Right Arrow returned it to the original position. The owner heard a low-pitched repeating sound. The owner screenshot shows the green dot against a dark background and captures one instant of presentation.
- The assistant read the app bundle version (RetroArch 1.22.2, build 1) and local host metadata (macOS 26.6.2, build 25G83, arm64). The prepared command used `--config` with the isolated config, `-L` with the installed Gamebloke module, and the manifest-selected diagnostic as its content argument.
- Read-only inspection of the same running RetroArch window observed the title `RetroArch Gamebloke 0.0.0` and the diagnostic’s green marker. The title shows that RetroArch identifies the core in this direct launch route. The displayed name agrees with both matching name fields in the installed `.info`. The file matches the tracked metadata byte for byte and the prepared config points at its installed directory.
- The adapter also supplies its name and version through the Libretro runtime interface. The title can corroborate the configured core identity, while the source of the title text, display of fields exclusive to the `.info` file and menu enumeration remain unobserved.

## Deferred Ideas

Commercial gameplay, host audio characterization, and broader RetroArch discovery routes remain outside Phase 27.
