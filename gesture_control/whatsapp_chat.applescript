-- Chat names come from the local WhatsApp store. The selected header must agree before typing.
on attributeValue(e, key)
    tell application "System Events"
        try
            return value of attribute key of e
        on error
            return missing value
        end try
    end tell
end attributeValue

on normalizedTitle(valueText)
    if valueText is missing value then return ""
    set previousDelimiters to AppleScript's text item delimiters
    set AppleScript's text item delimiters to {character id 8206, character id 8207}
    set parts to text items of (valueText as text)
    set AppleScript's text item delimiters to ""
    set titleText to parts as text
    set AppleScript's text item delimiters to previousDelimiters
    return titleText
end normalizedTitle

on matchesControl(e, key, wantedTitle)
    if my attributeValue(e, "AXIdentifier") is not key then return false
    return wantedTitle is missing value or my normalizedTitle(my attributeValue(e, "AXDescription")) is wantedTitle
end matchesControl

on locate(e, key, depth, wantedTitle)
    if depth > 20 then return missing value
    set ident to my attributeValue(e, "AXIdentifier")
    if ident is key and (wantedTitle is missing value or my normalizedTitle(my attributeValue(e, "AXDescription")) is wantedTitle) then return e
    if ident is in {"ChatMessagesTableView", "ChatListView_TableView"} then return missing value
    tell application "System Events"
        set roles to role of UI elements of e
        set kids to UI elements of e
        repeat with i from 1 to count of kids
            set kidRole to item i of roles
            set kid to item i of kids
            if kidRole is in {"AXButton", "AXGenericElement", "AXTextArea", "AXTextField"} then
                if my matchesControl(kid, key, wantedTitle) then return kid
            else if kidRole is in {"AXGroup", "AXHeading", "AXScrollArea", "AXList", "AXSplitGroup", "AXLayoutArea"} then
                set found to my locate(kid, key, depth + 1, wantedTitle)
                if found is not missing value then return found
            end if
        end repeat
    end tell
    return missing value
end locate

-- Scope the common Catalyst layout before walking its controls. The identifiers still verify
-- the controls, and a changed layout falls back to finding them from the whole window.
on uiPath(e, indexes)
    tell application "System Events"
        try
            repeat with indexItem in indexes
                set i to contents of indexItem
                set e to UI element i of e
            end repeat
            return e
        on error
            return missing value
        end try
    end tell
end uiPath

on inPane(theWindow, subpath, key, wantedTitle)
    set pane to my uiPath(theWindow, {1, 1, 2, 1, 2, 1, 1, 1} & subpath)
    if pane is not missing value then
        try
            set found to my locate(pane, key, 0, wantedTitle)
            if found is not missing value then return found
        end try
    end if
    return my locate(theWindow, key, 0, wantedTitle)
end inPane

on exactRow(listView, chatName)
    if listView is missing value then return missing value
    set matches to {}
    tell application "System Events"
        set kids to UI elements of listView
        set labels to description of UI elements of listView
        set roles to role of UI elements of listView
        repeat with i from 1 to count of kids
            if item i of roles is in {"AXButton", "AXGenericElement"} and my normalizedTitle(item i of labels) is chatName then ¬
                set end of matches to item i of kids
        end repeat
    end tell
    if (count of matches) is 1 then return item 1 of matches
    return missing value
end exactRow

on openRow(target)
    tell application "System Events"
        try
            perform action "AXPress" of target
        on error
            click target
        end try
    end tell
end openRow

on chatSelected(theWindow, chatName)
    set navigationBar to my uiPath(theWindow, {1, 1, 2, 1, 2, 1, 1, 1, 3, 1, 1})
    if my attributeValue(navigationBar, "AXIdentifier") is "WDSNavigationBar" then
        set header to my locate(navigationBar, "NavigationBar_ConversationHeader", 0, missing value)
    else
        set header to my inPane(theWindow, {3}, "NavigationBar_ConversationHeader", missing value)
    end if
    return header is not missing value and my normalizedTitle(my attributeValue(header, "AXDescription")) is chatName
end chatSelected

on run argv
    set operation to item 1 of argv
    set chatName to my normalizedTitle(item 2 of argv)
    set messageText to item 3 of argv
    if operation is "open" then
        tell application "WhatsApp"
            reopen
            activate
        end tell
        tell application "System Events" to tell process "WhatsApp"
            set frontmost to true
            repeat 15 times
                if (count of windows) > 0 then exit repeat
                delay 0.15
            end repeat
            if (count of windows) is 0 then error "WhatsApp has no window."
            set theWindow to window 1
            if my chatSelected(theWindow, chatName) then return "open"
            set chatList to my inPane(theWindow, {1}, "ChatListView_TableView", missing value)
            set target to my exactRow(chatList, chatName)
            if target is missing value then return "search"
            my openRow(target)
            repeat 10 times
                delay 0.15
                if my chatSelected(window 1, chatName) then return "open"
            end repeat
            error "The selected chat could not be verified."
        end tell
    end if
    if operation is "search" then
        tell application "WhatsApp" to activate
        delay 0.25
        tell application "System Events" to tell process "WhatsApp"
            set frontmost to true
            if not frontmost or (count of windows) is 0 then error "WhatsApp lost focus."
            set target to my searchForChat(window 1, chatName)
            if target is missing value then error "No unique search result."
            my openRow(target)
            repeat 10 times
                delay 0.15
                if my chatSelected(window 1, chatName) then return "open"
            end repeat
            error "The selected search result could not be verified."
        end tell
    end if
    if operation is not "send" or messageText is "" then error "Invalid WhatsApp operation."
    tell application "WhatsApp" to activate
    delay 0.25
    tell application "System Events" to tell process "WhatsApp"
        set frontmost to true
        if not frontmost or (count of windows) is 0 then error "WhatsApp lost focus."
        set theWindow to window 1
        if not my chatSelected(theWindow, chatName) then error "The selected chat changed."
        set composer to my inPane(theWindow, {3, 1, 2, 1, 1, 4}, "ChatBar_ComposerTextView", missing value)
        if composer is missing value then error "WhatsApp's composer is unavailable."
        set existingText to my normalizedTitle(my attributeValue(composer, "AXValue"))
        set placeholderText to my normalizedTitle(my attributeValue(composer, "AXPlaceholderValue"))
        if existingText is not "" and existingText is not placeholderText then error "The chat already has a draft."
        click composer
        delay 0.15
        set focusedElement to value of attribute "AXFocusedUIElement"
        if my attributeValue(focusedElement, "AXIdentifier") ¬
            is not "ChatBar_ComposerTextView" then error "The composer did not take focus."
        keystroke "v" using command down
        delay 0.25
        considering case, diacriticals, punctuation, hyphens and white space
            if my attributeValue(composer, "AXValue") is not messageText then error "The draft could not be verified."
        end considering
        set sendControl to my inPane(window 1, {3, 1, 2, 1, 1, 4}, "ChatBar_SendButton", missing value)
        if not frontmost or not my chatSelected(window 1, chatName) then error "The selected chat changed."
        considering case, diacriticals, punctuation, hyphens and white space
            if my attributeValue(composer, "AXValue") is not messageText then error "The draft changed."
        end considering
        if sendControl is missing value then error "The WhatsApp send control is unavailable."
        perform action "AXPress" of sendControl
        return "send"
    end tell
end run

on searchForChat(theWindow, chatName)
    tell application "System Events" to tell process "WhatsApp"
        set searchField to value of attribute "AXFocusedUIElement"
        if my attributeValue(searchField, "AXIdentifier") is not "TokenizedSearchBar_TextView" then
            keystroke "f" using command down
            delay 0.25
            set searchField to value of attribute "AXFocusedUIElement"
        end if
        if my attributeValue(searchField, "AXIdentifier") is not "TokenizedSearchBar_TextView" then return missing value
        if my normalizedTitle(my attributeValue(searchField, "AXValue")) is not chatName then
            keystroke "a" using command down
            delay 0.15
            keystroke "v" using command down
        end if
        repeat 4 times
            delay 0.25
            set resultRow to my inPane(theWindow, {1}, "ChatListSearchView_ChatResult", chatName)
            if resultRow is not missing value then return resultRow
        end repeat
    end tell
    return missing value
end searchForChat
