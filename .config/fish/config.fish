if status is-interactive
    if type -q starship
        starship init fish | source
    end
end

function fish_greeting
    fastfetch
end

# Added by Antigravity CLI installer
set -gx PATH "/home/vardhan/.local/bin" $PATH
