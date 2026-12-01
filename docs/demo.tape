Output docs/assets/demo.gif

Set Width 1200
Set Height 760
Set FontSize 16
Set Padding 20
Set MarginFill "#0b1220"
Set Theme "Catppuccin Mocha"
Set TypingSpeed 45ms
Set Framerate 30

# ttyd needs ~1 s to draw the shell prompt. Record only after it is there,
# with the command already typed, so the GIF preview is never blank and the
# loop has no dead frames.
Hide
Wait /^\s*>\s*$/
Type "poseidon demo"
Show
Sleep 500ms
Enter
Sleep 7s
