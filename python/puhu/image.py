"""
Python Image class that wraps the Rust Puhu implementation
"""

from pathlib import Path
from typing import Any, Optional, Tuple, Union

from ._core import Image as RustImage
from .enums import Palette, Resampling, Transpose

_BAND_NAMES: dict = {
    "L": ("L",),
    "LA": ("L", "A"),
    "RGB": ("R", "G", "B"),
    "RGBA": ("R", "G", "B", "A"),
    "I": ("I",),
}

_CHANNELS_TO_MODE: dict = {1: "L", 2: "LA", 3: "RGB", 4: "RGBA"}


class Image:
    """
    A high-performance image class backed by Rust.

    This class provides a Pillow-compatible API while leveraging Rust's
    performance and memory safety for all image operations.
    """

    def __init__(self, rust_image=None):
        """Initialize an Image instance."""
        if RustImage is None:
            raise ImportError(
                "Puhu Rust extension not available. "
                "Please install with: pip install puhu"
            )

        if rust_image is None:
            rust_image = RustImage()
        self._rust_image = rust_image

    @classmethod
    def open(
        cls,
        fp: Union[str, Path, bytes],
        mode: Optional[str] = None,
        formats: Optional[list] = None,
    ) -> "Image":
        """
        Open an image file.

        Args:
            fp: File path, file object, or bytes
            mode: Optional mode hint TODO: implement
            formats: Optional list of formats to try TODO: implement

        Returns:
            Image instance
        """
        if isinstance(fp, Path):
            fp = str(fp)

        rust_image = RustImage.open(fp)
        return cls(rust_image)

    @classmethod
    def new(
        cls,
        mode: str,
        size: Tuple[int, int],
        color: Union[int, Tuple[int, ...], str, None] = 0,
    ) -> "Image":
        """
        Create a new image with the given mode and size.

        Args:
            mode: Image mode (e.g., 'RGB', 'RGBA', 'L', 'LA')
            size: Image size as (width, height)
            color: Fill color. Can be:
                - Single integer for grayscale modes
                - Tuple of integers for RGB/RGBA modes
                - String color name or hex code (e.g., 'red', '#ff0000')
                - Default is 0 (black/transparent)

        Returns:
            New Image instance
        """
        rust_image = RustImage.new(mode, size, color)
        return cls(rust_image)

    @classmethod
    def fromarray(cls, obj, mode: Optional[str] = None) -> "Image":
        """
        Create an image from an object exporting the array interface
            (e.g. a NumPy array).

        The pixel data is copied; later changes to the array do not
        affect the image.

        Args:
            obj: An object with an ``__array_interface__`` attribute and a
                ``tobytes()`` method (such as a NumPy array), dtype uint8,
                shape (H, W) or (H, W, 1) for L, (H, W, 2) for LA,
                (H, W, 3) for RGB, or (H, W, 4) for RGBA. Non-contiguous
                arrays are supported.
            mode: Optional mode. It must match the mode implied by the
                array's shape; it is accepted for Pillow compatibility.

        Returns:
            New Image instance
        """
        try:
            interface = obj.__array_interface__
        except AttributeError as e:
            raise TypeError(
                "fromarray() expects an object exposing __array_interface__ (e.g. a NumPy array)"
            ) from e
        if not callable(getattr(obj, "tobytes", None)):
            raise TypeError("fromarray() expects an object with a tobytes() method")

        shape = interface["shape"]
        typestr = interface["typestr"]

        if typestr != "|u1":
            raise TypeError(
                f"fromarray() currently only supports uint8 data, got dtype '{typestr}'"
            )

        if len(shape) == 2:
            height, width = shape
            inferred_mode = "L"
        elif len(shape) == 3:
            height, width, channels = shape
            inferred_mode = _CHANNELS_TO_MODE.get(channels)
            if inferred_mode is None:
                raise ValueError(
                    f"Unsupported number of channels: {channels} (expected 1 to 4)"
                )
        else:
            raise ValueError(f"Expected a 2D or 3D array, got {len(shape)}D")

        if height == 0 or width == 0:
            raise ValueError(
                f"Image dimensions must be greater than 0, got shape {shape}"
            )

        if mode is not None and mode != inferred_mode:
            raise ValueError(
                f"mode '{mode}' does not match array shape {shape} (implies '{inferred_mode}')"
            )

        # tobytes() returns C-ordered bytes, so strided views are handled correctly.
        rust_image = RustImage.from_bytes(obj.tobytes(), width, height, inferred_mode)

        return cls(rust_image)

    def save(
        self, fp: Union[str, Path], format: Optional[str] = None, **options
    ) -> None:
        """
        Save the image to a file.

        Args:
            fp: File path to save to
            format: Image format (e.g., 'JPEG', 'PNG')
            **options: Additional save options (TODO: implement)
        """
        if isinstance(fp, Path):
            fp = str(fp)

        self._rust_image.save(fp, format)

    def resize(
        self,
        size: Tuple[int, int],
        resample: Union[int, str] = Resampling.BILINEAR,
    ) -> "Image":
        """
        Resize the image.

        Args:
            size: Target size as (width, height)
            resample: Resampling filter

        Returns:
            New resized Image instance
        """
        if isinstance(resample, int):
            resample = Resampling.from_int(resample)

        rust_image = self._rust_image.resize(size, resample)
        return Image(rust_image)

    def crop(self, box: Tuple[int, int, int, int]) -> "Image":
        """
        Crop the image.

        Args:
            box: Crop box as (left, top, right, bottom)

        Returns:
            New cropped Image instance
        """
        # Convert Pillow-style box (left, top, right, bottom) to
        # our format (x, y, width, height)
        left, top, right, bottom = box
        width = right - left
        height = bottom - top

        rust_image = self._rust_image.crop((left, top, width, height))
        return Image(rust_image)

    def rotate(
        self,
        angle: float,
        expand: bool = False,
        fillcolor: Optional[Any] = None,
    ) -> "Image":
        """
        Rotate the image.

        Args:
            angle: Rotation angle in degrees
            expand: Whether to expand the image to fit the rotated content
            fillcolor: Fill color for empty areas (TODO: implement)

        Returns:
            New rotated Image instance
        """
        # Only support 90-degree rotations TODO: implement arbitrary angles
        angle = angle % 360

        if angle in [90, 180, 270]:
            rust_image = self._rust_image.rotate(float(angle))
        else:
            raise NotImplementedError(
                f"Arbitrary angle rotation ({angle}°) not yet implemented. "
                "Only 90°, 180°, and 270° rotations are supported."
            )

        return Image(rust_image)

    def transpose(self, method: Union[int, str]) -> "Image":
        """
        Transpose the image.

        Args:
            method: Transpose method

        Returns:
            New transposed Image instance
        """
        if isinstance(method, int):
            method = Transpose.from_int(method)

        if method == Transpose.FLIP_LEFT_RIGHT:
            method_str = "FLIP_LEFT_RIGHT"
        elif method == Transpose.FLIP_TOP_BOTTOM:
            method_str = "FLIP_TOP_BOTTOM"
        elif method == Transpose.ROTATE_90:
            method_str = "ROTATE_90"
        elif method == Transpose.ROTATE_180:
            method_str = "ROTATE_180"
        elif method == Transpose.ROTATE_270:
            method_str = "ROTATE_270"
        else:
            raise NotImplementedError(f"Transpose method {method} not yet implemented")

        rust_image = self._rust_image.transpose(method_str)

        return Image(rust_image)

    def copy(self) -> "Image":
        """Create a copy of the image."""
        rust_image = self._rust_image.copy()
        return Image(rust_image)

    def split(self) -> Tuple["Image", ...]:
        """
        Split this image into individual bands.

        Returns a tuple of L-mode images, one per band. For single-band
        images (L) the tuple contains a copy of the original.
        """
        return tuple(Image(band) for band in self._rust_image.split())

    def getbands(self) -> Tuple[str, ...]:
        """Return a tuple containing the name of each band in the image."""
        return _BAND_NAMES.get(self.mode, (self.mode,))

    def thumbnail(
        self,
        size: Tuple[int, int],
        resample: Union[int, str] = Resampling.BICUBIC,
    ) -> None:
        """
        Create a thumbnail version of the image in-place.

        Args:
            size: Maximum size as (width, height)
            resample: Resampling filter
        """
        # Calculate thumbnail size preserving aspect ratio
        current_width, current_height = self.size
        max_width, max_height = size

        width_ratio = max_width / current_width
        height_ratio = max_height / current_height
        scale = min(width_ratio, height_ratio)

        new_width = int(current_width * scale)
        new_height = int(current_height * scale)

        # Resize in-place by replacing the rust image
        self._rust_image = self._rust_image.resize((new_width, new_height), resample)

    def to_bytes(self) -> bytes:
        """Get the raw pixel data as bytes."""
        return self._rust_image.to_bytes()

    def convert(
        self,
        mode: str,
        matrix: Optional[Tuple[float, ...]] = None,
        dither: Optional[str] = None,
        palette: str = Palette.WEB,
        colors: int = 256,
    ) -> "Image":
        """
        Convert the image to a different mode.

        Args:
            mode: Target mode (e.g., 'L', 'RGB', 'RGBA', 'LA', '1', 'P')
            matrix: Optional conversion matrix (4-tuple or 12-tuple of floats).
                   If given, this should be a 4- or 12-tuple containing floating point values.
            dither: Dithering method, used when converting from mode "RGB" to "P"
                   or from "RGB" or "L" to "1". Available methods are "NONE" or
                   "FLOYDSTEINBERG" (default). Note that this is not used when matrix is supplied.
            palette: Palette to use when converting from mode "RGB" to "P".
                    Available palettes are "WEB" (default) or "ADAPTIVE".
            colors: Number of colors to use for the "ADAPTIVE" palette. Defaults to 256.

        Returns:
            Image instance in the target mode

        Examples:
            >>> img = Image.new('RGB', (100, 100))
            >>> gray = img.convert('L')  # Convert to grayscale
            >>> rgba = img.convert('RGBA')  # Add alpha channel
            >>> bw = img.convert('1')  # Convert to black and white with dithering
            >>> bw_no_dither = img.convert('1', dither='NONE')  # No dithering
            >>> palette_img = img.convert('P', palette='ADAPTIVE', colors=128)  # 128-color palette
        """
        matrix_list = list(matrix) if matrix is not None else None

        rust_image = self._rust_image.convert(
            mode, matrix=matrix_list, dither=dither, palette=palette, colors=colors
        )
        return Image(rust_image)

    def paste(
        self,
        im: Union["Image", Tuple[int, ...], int],
        box: Union["Image", Tuple[int, int], Tuple[int, int, int, int], None] = None,
        mask: Optional["Image"] = None,
    ) -> None:
        """
        Paste another image into this image.

        The box argument is either a 2-tuple giving the upper left corner,
        a 4-tuple defining the left, upper, right, and lower pixel coordinate,
        or None (same as (0, 0)). If a 4-tuple is given, the size of the pasted
        image must match the size of the region.

        If the modes don't match, the pasted image is converted to the mode of
        this image.

        Instead of an image, the source can be an integer or tuple containing
        pixel values. The method then fills the region with the given color.

        If a mask is given, this method updates only the regions indicated by
        the mask. You can use either "1", "L", "LA", "RGBA" or "RGBa" images
        (the alpha band is used as mask). Where the mask is 255, the given
        image is copied as is. Where the mask is 0, the current value is
        preserved. Intermediate values will mix the two images together.

        Args:
            im: Source image or pixel value (integer or tuple)
            box: An optional 4-tuple giving the region to paste into.
                If a 2-tuple is used instead, it's treated as the upper left corner.
                If omitted or None, the source is pasted into the upper left corner.
                If an image is given as the second argument and there is no third,
                the box defaults to (0, 0), and the second argument is interpreted
                as a mask image.
            mask: An optional mask image.

        Examples:
            >>> bg = Image.new('RGB', (200, 200), (255, 255, 255))
            >>> fg = Image.new('RGB', (50, 50), (255, 0, 0))
            >>> bg.paste(fg, (10, 10))  # Paste at position (10, 10)
            >>> bg.paste((0, 255, 0), (20, 20, 70, 70))  # Fill region with green
            >>> mask = Image.new('L', (50, 50), 128)  # 50% transparency
            >>> bg.paste(fg, (30, 30), mask)  # Paste with mask
        """
        # Convert Image wrapper to Rust image if needed
        if isinstance(im, Image):
            rust_im = im._rust_image
        else:
            rust_im = im

        # Handle box, can be Image (mask), tuple, or None
        if isinstance(box, Image):
            rust_box = box._rust_image
            rust_mask = None
        else:
            rust_box = box
            rust_mask = mask._rust_image if mask is not None else None

        self._rust_image.paste(rust_im, rust_box, rust_mask)

    # Properties
    @property
    def size(self) -> Tuple[int, int]:
        """Image size as (width, height)."""
        return self._rust_image.size

    @property
    def width(self) -> int:
        """Image width in pixels."""
        return self._rust_image.width

    @property
    def height(self) -> int:
        """Image height in pixels."""
        return self._rust_image.height

    @property
    def mode(self) -> str:
        """Image mode (e.g., 'RGB', 'RGBA', 'L')."""
        return self._rust_image.mode

    @property
    def format(self) -> Optional[str]:
        """Image format (e.g., 'JPEG', 'PNG')."""
        return self._rust_image.format

    @property
    def info(self) -> dict:
        """Image metadata dictionary."""
        # TODO: Implement metadata extraction in Rust
        return {}

    def __repr__(self) -> str:
        """String representation of the image."""
        return self._rust_image.__repr__()

    def __eq__(self, other) -> bool:
        """Compare two images for equality."""
        if not isinstance(other, Image):
            return False

        # Basic comparison TODO: improve with pixel-level comparison
        return (
            self.size == other.size
            and self.mode == other.mode
            and self.to_bytes() == other.to_bytes()
        )
