# Azure

Рабочий стол для **CachyOS / Arch Linux** на niri и Waybar. В версии **[0.4.0](CHANGELOG.md)** появился экран входа Azure Tide для SDDM.

[Скачать релиз](https://github.com/mays1r/azure-dots/releases/latest) · [История изменений](CHANGELOG.md) · [Все настройки и клавиши](docs/GUIDE.md)

![Azure Tide · экран входа](docs/tide.jpg)

## Установка

Нужны Git и действующий экран входа SDDM. Запускай от обычного пользователя.

```bash
git clone https://github.com/mays1r/azure-dots.git ~/.local/share/dotfiles/azure
cd ~/.local/share/dotfiles/azure
./install --theme
```

Подтверди установку пакетов. При следующем входе выбери **Azure** внизу слева. Флаг `--theme` меняет оформление SDDM для всех пользователей. Если хочешь сохранить текущую тему, запусти `./install` без флага.

**Уже установлен Azure?** Нажми **Win + I → Обновления → Обновить из GitHub**. Заново открой настройки, затем выбери **Оформление → Просмотр → Включить**. [Как вернуть прежнюю тему](docs/SDDM.md#откат).

| Выбор сеанса | Оформление |
| --- | --- |
| [![Выбор рабочего стола](docs/sessions.jpg)](docs/sessions.jpg) | [![Настройки входа](docs/appearance.png)](docs/appearance.png) |

## Рабочий стол

| Главная | Нижняя панель и Нимб |
| --- | --- |
| [![Главная](docs/desktop.png)](docs/desktop.png) | [![Нимб](docs/nimb.png)](docs/nimb.png) |
| **Клавиатура** | **Боковая панель** |
| [![Клавиатура](docs/keyboard.png)](docs/keyboard.png) | [![Панель слева](docs/left.png)](docs/left.png) |

**Win + Пробел** — поиск · **Win + B** — браузер · **Win + T** — Kitty · **Win + I** — настройки

[Галерея SDDM](docs/SDDM.md) · [Раздельные конфиги](docs/GUIDE.md#несколько-наборов-дотфайлов) · [Все сочетания](docs/GUIDE.md#клавиши)
