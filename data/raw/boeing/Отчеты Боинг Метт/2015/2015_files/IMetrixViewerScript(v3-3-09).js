function getReport(r)
{
    var report = document.getElementById('div'+r.id);
    var box = document.getElementById("container").childNodes;
    var links = document.getElementById("menu").getElementsByTagName('a');    
    var linksbox = document.getElementById("menu").getElementsByTagName('div');
    for( var j = 0; j < links.length; j++)
    {
        links[j].className = "linkNotSelected";
    }
    for(var i = 0 ; i < linksbox.length; i++)
    {
        if(linksbox[i].id == r.id)
        {
            linksbox[i].className = "selected";
        }
        else
        {
            linksbox[i].className = "notSelected";
        }
    }
    r.className = "linkSelected";
    for(var k = 0; k < box.length ;k++)
    {   
        if(box[k].nodeName == "DIV")
        {
            if(box[k].id == report.id && report.style.display == 'block')
            {
                return;
            }
            else
            {
                box[k].style.display = 'none';
            }
        }
    }
    report.style.display = 'block';
    window.status = "View " + r.id;
}

function loadReport()
{   
    if(document.getElementById("mainmenu"))
    {
        var box = document.getElementById("container").childNodes;
        var menuLinks = document.getElementById("menu").getElementsByTagName('a');
        
        if(box != null) 
        {
            getReport(menuLinks[0]);
        }
        else
        {return;}
    }
    else
    {return;}
}