import QtQuick 2.0
import calamares.slideshow 1.0

// Feather OS install slideshow: flat "status page" slides, changing every 7 seconds.
Presentation {
    id: presentation

    Timer {
        interval: 7000
        running: presentation.activatedInCalamares
        repeat: true
        onTriggered: presentation.goToNextSlide()
    }

    Slide {
        Rectangle { anchors.fill: parent; color: "#fafafa" }
        Column {
            anchors.centerIn: parent; spacing: 14; width: parent.width - 80
            Image { anchors.horizontalCenter: parent.horizontalCenter; source: "logo.png"; width: 96; height: 96
                    fillMode: Image.PreserveAspectFit; smooth: true }
            Text { anchors.horizontalCenter: parent.horizontalCenter; text: "Installing Feather OS"
                   font.pixelSize: 26; font.weight: Font.ExtraBold; color: "#1a1a1a" }
            Text { anchors.horizontalCenter: parent.horizontalCenter; text: "Sit back while everything is set up."; width: parent.width
                   horizontalAlignment: Text.AlignHCenter; wrapMode: Text.WordWrap
                   font.pixelSize: 15; color: "#5e5c64" }
        }
    }

    Slide {
        Rectangle { anchors.fill: parent; color: "#fafafa" }
        Column {
            anchors.centerIn: parent; spacing: 14; width: parent.width - 80
            Image { anchors.horizontalCenter: parent.horizontalCenter; source: "logo.png"; width: 96; height: 96
                    fillMode: Image.PreserveAspectFit; smooth: true }
            Text { anchors.horizontalCenter: parent.horizontalCenter; text: "Simple by design"
                   font.pixelSize: 26; font.weight: Font.ExtraBold; color: "#1a1a1a" }
            Text { anchors.horizontalCenter: parent.horizontalCenter; text: "A calm desktop with a dock that stays out of your way."; width: parent.width
                   horizontalAlignment: Text.AlignHCenter; wrapMode: Text.WordWrap
                   font.pixelSize: 15; color: "#5e5c64" }
        }
    }

    Slide {
        Rectangle { anchors.fill: parent; color: "#fafafa" }
        Column {
            anchors.centerIn: parent; spacing: 14; width: parent.width - 80
            Image { anchors.horizontalCenter: parent.horizontalCenter; source: "logo.png"; width: 96; height: 96
                    fillMode: Image.PreserveAspectFit; smooth: true }
            Text { anchors.horizontalCenter: parent.horizontalCenter; text: "Made for older PCs"
                   font.pixelSize: 26; font.weight: Font.ExtraBold; color: "#1a1a1a" }
            Text { anchors.horizontalCenter: parent.horizontalCenter; text: "Runs well on as little as 256 MB of memory."; width: parent.width
                   horizontalAlignment: Text.AlignHCenter; wrapMode: Text.WordWrap
                   font.pixelSize: 15; color: "#5e5c64" }
        }
    }
}
