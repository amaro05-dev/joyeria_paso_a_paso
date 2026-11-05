from django.shortcuts import render


def inicio(request):
    contexto = {
        "nombre_tienda": "MI Joyería de plata",
        "mensaje": "Encuentra tu próxima joya favorita.",
    }

    return render(request, "inicio.html", contexto)