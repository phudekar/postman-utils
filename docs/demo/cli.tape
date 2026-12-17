# Record with: vhs docs/demo/cli.tape
Output docs/demo/cli.gif
Set Shell "bash"
Set FontSize 16
Set Width 1280
Set Height 720
Set Padding 16
Set Theme "Catppuccin Mocha"
Set TypingSpeed 60ms

Source docs/demo/setup.tape

Type "postman-utils backup list" Sleep 300ms Enter
Sleep 3s
Type "postman-utils backup sync --dry-run" Sleep 300ms Enter
Sleep 2.5s
Type "postman-utils backup sync --include-outdated" Sleep 300ms Enter
Sleep 4.5s
Hide
Type "kill %1; clear" Enter
