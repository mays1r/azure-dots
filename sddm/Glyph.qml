import QtQuick

Canvas {
    id: glyph
    property string symbol
    property color ink: "#e6f6ff"
    implicitWidth: 22
    implicitHeight: 22
    onInkChanged: requestPaint()
    onSymbolChanged: requestPaint()
    onPaint: {
        let c = getContext("2d")
        c.reset()
        c.scale(width / 24, height / 24)
        c.lineWidth = 1.75
        c.lineCap = "round"
        c.lineJoin = "round"
        c.strokeStyle = ink
        function path(...v) {
            c.moveTo(v[0], v[1])
            for (let i=2; i<v.length; i+=2) c.lineTo(v[i], v[i+1])
        }
        c.beginPath()
        switch(symbol) {
        case "logo": path(2,20,12,3,22,20,12,15,2,20);path(12,3,12,15);break
        case "display": c.roundedRect(2,4,20,14,2,2);path(12,18,12,21);path(8,21,16,21);break
        case "down": path(6,9,12,15,18,9);break
        case "next": path(4,12,20,12);path(13,5,20,12,13,19);break
        case "lock": c.roundedRect(5,10,14,11,2,2);path(8,10,8,7);c.arc(12,7,4,Math.PI,2*Math.PI);c.lineTo(16,10);path(12,14,12,17);break
        case "switch": path(4,8,19,8,15,4);path(20,16,5,16,9,20);break
        case "power": c.arc(12,13,8.5,-1.02,Math.PI+1.02);path(12,2,12,12);break
        case "restart": c.arc(12,12,8.5,-.55,Math.PI*1.20);path(5,1.5,5,7,10.5,7);break
        case "sleep": c.moveTo(10,3);c.bezierCurveTo(-2,7,5,26,17,20);c.lineTo(21,16);c.bezierCurveTo(14,18,7,11,10,3);break
        case "keyboard": c.roundedRect(1,5,22,14,2,2);path(8,15,16,15)
            for (let j of [9,12]) for (let k of [5,8.5,12,15.5,19]) path(k,j,k+.1,j)
            break
        }
        c.stroke()
    }
}
