from django.shortcuts import render

# Create your views here.
from django.contrib.auth import login
from django.shortcuts import redirect, render
from django.views.decorators.http import require_http_methods

from .forms import RegistroClienteForm


@require_http_methods(["GET", "POST"])
def registro(request):
    if request.user.is_authenticated:
        return redirect("catalogo:catalogo")

    if request.method == "POST":
        formulario = RegistroClienteForm(request.POST)

        if formulario.is_valid():
            usuario = formulario.save()
            login(request, usuario)

            return redirect("catalogo:catalogo")
    else:
        formulario = RegistroClienteForm()

    return render(
        request,
        "cuentas/registro.html",
        {"form": formulario},
    )