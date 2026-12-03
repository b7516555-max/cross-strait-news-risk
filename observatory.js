(function () {
  "use strict";
  var root=document.documentElement;
  var saved="";
  try { saved=localStorage.getItem("theme")||""; } catch (ignore) {}
  if(saved==="dark"||saved==="light")root.setAttribute("data-theme",saved);
  var button=document.getElementById("theme-toggle");
  if(button)button.addEventListener("click",function(){
    var next=root.getAttribute("data-theme")==="dark"?"light":"dark";
    root.setAttribute("data-theme",next);
    try { localStorage.setItem("theme",next); } catch (ignore) {}
  });
}());
