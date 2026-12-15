"""Regresja niezależnej widoczności i kolejności nakładania siatek H3."""
import unittest
from types import SimpleNamespace
from unittest.mock import Mock
from main import GISApp
from map_tools import MapTools


# Zastępnik stanu kontrolki Tkinter do testów logiki bez uruchamiania okna.
class Flag:
    def __init__(self): self.value=False
    def get(self): return self.value
    def set(self,value): self.value=value


class LayerVisibilityTests(unittest.TestCase):
    def state(self):
        # set() tworzy zbiór bez duplikatów, dict() słownik klucz–wartość, tuple() niezmienną krotkę.
        # Wyrażenie z for wewnątrz nawiasów tworzy kolekcję lub generator bez rozpisywania osobnej pętli.
        layers=[dict(table=f'h3_r{r}',key=r,is_grid=True,visible=Flag(),bounds=None) for r in (6,7,8)]
        # set() tworzy zbiór bez duplikatów, dict() słownik klucz–wartość, tuple() niezmienną krotkę.
        # lambda tworzy krótką funkcję anonimową, np. jako klucz sortowania lub callback przycisku.
        # Mock/patch zastępują zależności w teście, SimpleNamespace tworzy prosty obiekt atrybutów, ExitStack zarządza kontekstami.
        return SimpleNamespace(layers=layers,cache={},error_keys=set(),map=Mock(),
            refresh_layer_tree=Mock(),cell_info=Mock(),fit_bounds=Mock(),schedule_draw=Mock(),
            selected_layer=lambda:layers[0])

    def test_enabling_three_grids_preserves_other_visible_grids(self):
        state=self.state()
        # Wyrażenie z for wewnątrz nawiasów tworzy kolekcję lub generator bez rozpisywania osobnej pętli.
        for r in (6,7,8): GISApp.choose_resolution(state,f'h3_r{r}')
        # any() zwraca True, gdy co najmniej jeden warunek jest prawdziwy; all() wymaga wszystkich.
        # Asercje unittest sprawdzają oczekiwane wartości, tolerancję liczbową, wyjątki lub wywołania funkcji.
        self.assertTrue(all(l['visible'].get() for l in state.layers))

    def test_toggle_changes_only_selected_grid(self):
        state=self.state()
        for layer in state.layers: layer['visible'].set(True)
        MapTools.toggle_layer(state)
        # Asercje unittest sprawdzają oczekiwane wartości, tolerancję liczbową, wyjątki lub wywołania funkcji.
        self.assertEqual([l['visible'].get() for l in state.layers],[False,True,True])
        MapTools.toggle_layer(state)
        # any() zwraca True, gdy co najmniej jeden warunek jest prawdziwy; all() wymaga wszystkich.
        self.assertTrue(all(l['visible'].get() for l in state.layers))

    def test_reorder_preserves_visibility_and_changes_paint_order(self):
        state=self.state()
        for layer in state.layers: layer['visible'].set(True)
        MapTools.move_layer(state,1)
        self.assertEqual([l['key'] for l in state.layers],[7,6,8])
        # any() zwraca True, gdy co najmniej jeden warunek jest prawdziwy; all() wymaga wszystkich.
        self.assertTrue(all(l['visible'].get() for l in state.layers))
        state.schedule_draw.assert_called_once()


if __name__=='__main__': unittest.main()
