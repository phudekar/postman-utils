# Record with: vhs docs/demo/interactive.tape
Output docs/demo/interactive.gif
Set Shell "bash"
Set FontSize 16
Set Width 1280
Set Height 640
Set Padding 16
Set Theme "Catppuccin Mocha"
Set TypingSpeed 60ms

Source docs/demo/setup.tape

Type "postman-utils backup" Sleep 400ms Enter
Sleep 2.5s

# Browse and sort by status
Down@250ms 3
Sleep 800ms

# Filter, select and back up a single collection
Type "/" Sleep 300ms
Type "pay" Sleep 1s
Enter Sleep 400ms
Space Sleep 800ms
Type "b" Sleep 2s

# Clear the filter
Type "/" Ctrl+U Sleep 300ms Enter
Sleep 1s

# Back up everything that's missing (with confirmation)
Type "m" Sleep 2s
Type "y" Sleep 3.5s

# Sync the outdated ones too
Type "s" Sleep 1.5s
Type "y" Sleep 3s

Type "q"
Sleep 500ms
Hide
Type "kill %1; clear" Enter
