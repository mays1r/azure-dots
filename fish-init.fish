set -g fish_greeting
set -g fish_color_command 9edbff
set -g fish_color_param e0eaff
set -g fish_color_autosuggestion 77849c
set -g fish_color_error ff95ab
set -g fish_color_quote 93e6ce
if type -q starship
    starship init fish | source
end
