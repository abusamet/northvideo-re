# Automation Workflow

1. `northvideo-re analyze input.mp4 --html report.html`
2. Extract frames with the generated ffmpeg commands (user runs them).
3. `northvideo-re frames frames/ --fps 25`
4. Compare versions: `northvideo-re compare frames_a frames_b`
5. Summarize timeline, palette and pace for editing decisions.
