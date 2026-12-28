"""
Unit tests for Matlab wrap program
Author: Matthew Sklar, Varun Agrawal
Date: March 2019
"""
# pylint: disable=import-error, wrong-import-position

import filecmp
import os
import os.path as osp
from pathlib import Path
import re
import sys
import tempfile
import unittest
from unittest import mock

sys.path.append(osp.dirname(osp.dirname(osp.abspath(__file__))))

from gtwrap.matlab_wrapper import wrapper as matlab_wrapper_module
from gtwrap.matlab_wrapper import MatlabWrapper, MatlabWrapperCpp


class TestWrap(unittest.TestCase):
    """
    Test the Matlab wrapper
    """

    def setUp(self) -> None:
        super().setUp()

        # Set up all the directories
        self.TEST_DIR = osp.dirname(osp.realpath(__file__))
        self.INTERFACE_DIR = osp.join(self.TEST_DIR, "fixtures")
        self.MATLAB_TEST_DIR = osp.join(self.TEST_DIR, "expected", "matlab")
        self.MATLAB_ACTUAL_DIR = osp.join(self.TEST_DIR, "actual", "matlab")

        if not osp.exists(self.MATLAB_ACTUAL_DIR):
            os.mkdir(self.MATLAB_ACTUAL_DIR)

        # Generate the matlab.h file if it does not exist
        template_file = osp.join(self.TEST_DIR, "..", "gtwrap",
                                 "matlab_wrapper", "matlab_wrapper.tpl")
        if not osp.exists(template_file):
            with open(template_file, 'w', encoding="UTF-8") as tpl:
                tpl.write("#include <wrap/matlab.h>\n#include <map>\n")

        # Create the `actual/matlab` directory
        os.makedirs(self.MATLAB_ACTUAL_DIR, exist_ok=True)

    def compare_and_diff(self, file, actual):
        """
        Compute the comparison between the expected and actual file,
        and assert if diff is zero.
        """
        expected = osp.join(self.MATLAB_TEST_DIR, file)
        success = filecmp.cmp(actual, expected)

        if not success:
            os.system(f"diff {actual} {expected}")
        self.assertTrue(success, f"Mismatch for file {file}")

    def _make_fallback_template_root(self, root_name: str, create_matlab_header: bool) -> str:
        wrap_root = osp.join(self.MATLAB_ACTUAL_DIR, root_name)
        os.makedirs(osp.join(wrap_root, "gtwrap",
                    "matlab_wrapper"), exist_ok=True)
        os.makedirs(osp.join(wrap_root, "templates"), exist_ok=True)

        template_path = osp.join(
            wrap_root, "templates", "matlab_wrapper.tpl.in")
        with open(template_path, "w", encoding="UTF-8") as tpl:
            tpl.write(
                "#include <${GTWRAP_INCLUDE_NAME}/matlab.h>\n#include <map>\n")

        if create_matlab_header:
            with open(osp.join(wrap_root, "matlab.h"), "w", encoding="UTF-8") as matlab_h:
                matlab_h.write("// test header\n")

        wrapper_path = osp.join(wrap_root, "gtwrap",
                                "matlab_wrapper", "wrapper.py")
        with open(wrapper_path, "w", encoding="UTF-8") as wrapper_file:
            wrapper_file.write("# test wrapper path\n")

        return wrapper_path

    def test_template_loader_falls_back_to_tpl_in(self):
        with tempfile.TemporaryDirectory(dir=self.MATLAB_ACTUAL_DIR) as temp_dir:
            install_wrapper_path = self._make_fallback_template_root(
                osp.join(osp.basename(temp_dir), "gtwrap_install"), False)
            local_wrapper_path = self._make_fallback_template_root(
                osp.join(osp.basename(temp_dir), "wrap"), True)
            stale_wrapper_path = self._make_fallback_template_root(
                osp.join(osp.basename(temp_dir), "stale"), True)
            stale_tpl = osp.join(
                osp.dirname(stale_wrapper_path),
                "matlab_wrapper.tpl")
            with open(stale_tpl, "w", encoding="UTF-8") as tpl:
                tpl.write("#include <gtwrap/matlab.h>\n#include <map>\n")

            with mock.patch.object(matlab_wrapper_module, "__file__", install_wrapper_path):
                install_headers = MatlabWrapper._load_wrapper_file_headers()
            self.assertEqual(install_headers.splitlines()[
                             0], "#include <gtwrap/matlab.h>")

            with mock.patch.object(matlab_wrapper_module, "__file__", local_wrapper_path):
                local_headers = MatlabWrapper._load_wrapper_file_headers()
            self.assertEqual(local_headers.splitlines()[
                             0], "#include <wrap/matlab.h>")

            with mock.patch.object(matlab_wrapper_module, "__file__", stale_wrapper_path):
                stale_headers = MatlabWrapper._load_wrapper_file_headers()
            self.assertEqual(stale_headers.splitlines()[
                             0], "#include <stale/matlab.h>")

    def test_matrix_view_arguments(self):
        """Test that matrix view arguments use MATLAB double arrays directly."""
        file = osp.join(self.INTERFACE_DIR, 'matrix_views.i')

        wrapper = MatlabWrapper(module_name='matrix_views',
                                top_module_namespace=['gtsam'],
                                ignore_classes=[''])

        wrapper.wrap([file], path=self.MATLAB_ACTUAL_DIR)

        cpp_file = osp.join(self.MATLAB_ACTUAL_DIR, 'matrix_views_wrapper.cpp')
        with open(cpp_file, 'r', encoding='UTF-8') as f:
            cpp_content = f.read()

        self.assertIn(
            'gtsam::ConstMatrixView points = unwrapMatrixView< gtsam::ConstMatrixView >(in[1]);',
            cpp_content)
        self.assertIn('obj->acceptView(points);', cpp_content)
        self.assertIn('obj->scaleView(points,scale)', cpp_content)
        self.assertNotIn('unwrap< gtsam::ConstMatrixView >', cpp_content)
        self.assertNotIn('*points', cpp_content)

        m_file = osp.join(self.MATLAB_ACTUAL_DIR, '+gtsam',
                          'MatrixViewFixture.m')
        with open(m_file, 'r', encoding='UTF-8') as f:
            matlab_content = f.read()

        self.assertIn("isa(varargin{1},'double')", matlab_content)

        matlab_header = osp.join(self.TEST_DIR, '..', 'matlab.h')
        with open(matlab_header, 'r', encoding='UTF-8') as f:
            header_content = f.read()

        self.assertIn('unwrapMatrixView', header_content)
        self.assertIn('mxIsSparse(array)', header_content)
        self.assertIn('mwSize rows', header_content)
        self.assertIn('static_cast<unsigned long long>(rows)', header_content)
        self.assertIn('Eigen::Index m', header_content)
        self.assertIn('Stride(m, 1)', header_content)

    def test_typed_eigen_matrices_use_numeric_matlab_arrays(self):
        """Typed Eigen matrices preserve scalar classes and fixed dimensions."""
        file = osp.join(self.INTERFACE_DIR, 'typed_eigen.i')
        wrapper = MatlabWrapper(module_name='typed_eigen',
                                top_module_namespace=['typed_eigen'],
                                ignore_classes=[''])

        wrapper.wrap([file], path=self.MATLAB_ACTUAL_DIR)

        cpp_file = osp.join(self.MATLAB_ACTUAL_DIR, 'typed_eigen_wrapper.cpp')
        with open(cpp_file, 'r', encoding='UTF-8') as f:
            cpp_content = f.read()

        self.assertIn(
            'unwrap_eigen< Eigen::Matrix<uint8_t,Eigen::Dynamic,Eigen::Dynamic> >',
            cpp_content)
        self.assertIn(
            'unwrap_eigen< Eigen::Matrix<std::uint8_t,Eigen::Dynamic,Eigen::Dynamic> >',
            cpp_content)
        self.assertIn(
            'unwrap_eigen< Eigen::Matrix<float,Eigen::Dynamic,Eigen::Dynamic> >',
            cpp_content)
        self.assertIn(
            'unwrap_eigen< Eigen::Matrix<uint64_t,Eigen::Dynamic,1> >',
            cpp_content)
        self.assertIn(
            'unwrap_eigen< Eigen::Matrix<std::int16_t,2,3> >',
            cpp_content)
        self.assertGreaterEqual(cpp_content.count('wrap_eigen('), 3)

        m_file = osp.join(self.MATLAB_ACTUAL_DIR, '+typed_eigen',
                          'TypedEigenFixture.m')
        with open(m_file, 'r', encoding='UTF-8') as f:
            matlab_content = f.read()

        self.assertIn("isa(varargin{1},'uint8')", matlab_content)
        self.assertIn("isa(varargin{1},'single')", matlab_content)
        self.assertIn("isa(varargin{1},'uint64')", matlab_content)
        self.assertIn("isa(varargin{1},'int16')", matlab_content)
        self.assertIn('ismatrix(varargin{1})', matlab_content)
        self.assertIn('size(varargin{1},2)==1', matlab_content)
        self.assertIn('size(varargin{1},1)==2', matlab_content)
        self.assertIn('size(varargin{1},2)==3', matlab_content)

    def test_unsupported_typed_eigen_scalar_is_rejected(self):
        """Unsupported Eigen scalars fail generation instead of losing type."""
        file = osp.join(self.INTERFACE_DIR, 'typed_eigen_unsupported.i')
        wrapper = MatlabWrapper(module_name='typed_eigen_unsupported',
                                top_module_namespace=['typed_eigen'],
                                ignore_classes=[''])

        with self.assertRaisesRegex(ValueError,
                                    'Unsupported Eigen matrix scalar.*bool'):
            wrapper.wrap([file], path=self.MATLAB_ACTUAL_DIR)

    def test_geometry(self):
        """
        Check generation of matlab geometry wrapper.
        python3 wrap/matlab_wrapper.py --src wrap/tests/geometry.h
            --module_name geometry --out wrap/tests/actual-matlab
        """
        file = osp.join(self.INTERFACE_DIR, 'geometry.i')

        # Create MATLAB wrapper instance
        wrapper = MatlabWrapper(module_name='geometry',
                                top_module_namespace=['gtsam'],
                                ignore_classes=[''],
                                use_boost_serialization=True)

        wrapper.wrap([file], path=self.MATLAB_ACTUAL_DIR)

        files = ['+gtsam/Point2.m', '+gtsam/Point3.m', 'geometry_wrapper.cpp']

        self.assertTrue(osp.isdir(osp.join(self.MATLAB_ACTUAL_DIR, '+gtsam')))

        for file in files:
            actual = osp.join(self.MATLAB_ACTUAL_DIR, file)
            self.compare_and_diff(file, actual)

    def test_serializable_template_typedef(self):
        """Serialization metadata applies to one MATLAB typedef only."""
        source = osp.join(self.INTERFACE_DIR, 'serializable_typedef.i')
        wrapper = MatlabWrapper(module_name='serializable_typedef',
                                top_module_namespace=['gtsam'],
                                ignore_classes=[''],
                                use_boost_serialization=True)
        wrapper.wrap([source], path=self.MATLAB_ACTUAL_DIR)

        with open(osp.join(self.MATLAB_ACTUAL_DIR, '+gtsam',
                           'SerializableFixture.m'),
                  'r', encoding='UTF-8') as generated:
            serializable = generated.read()
        with open(osp.join(self.MATLAB_ACTUAL_DIR, '+gtsam', 'PlainFixture.m'),
                  'r', encoding='UTF-8') as generated:
            plain = generated.read()
        with open(osp.join(self.MATLAB_ACTUAL_DIR,
                           'serializable_typedef_wrapper.cpp'),
                  'r', encoding='UTF-8') as generated:
            cpp = generated.read()

        self.assertIn('string_serialize', serializable)
        self.assertIn('string_deserialize', serializable)
        self.assertNotIn('string_serialize', plain)
        self.assertNotIn('string_deserialize', plain)
        self.assertIn(
            'BOOST_CLASS_EXPORT_GUID(SerializableFixture, '
            '"gtsamSerializableFixture")', cpp)
        self.assertNotIn('BOOST_CLASS_EXPORT_GUID(PlainFixture', cpp)

    def test_matrix_view_arguments(self):
        """Test that matrix view arguments use MATLAB double arrays directly."""
        file = osp.join(self.INTERFACE_DIR, 'matrix_views.i')

        wrapper = MatlabWrapper(module_name='matrix_views',
                                top_module_namespace=['gtsam'],
                                ignore_classes=[''])

        wrapper.wrap([file], path=self.MATLAB_ACTUAL_DIR)

        cpp_file = osp.join(self.MATLAB_ACTUAL_DIR, 'matrix_views_wrapper.cpp')
        with open(cpp_file, 'r', encoding='UTF-8') as f:
            cpp_content = f.read()

        self.assertIn(
            'gtsam::ConstMatrixView points = unwrapMatrixView< gtsam::ConstMatrixView >(in[1]);',
            cpp_content)
        self.assertIn('obj->acceptView(points);', cpp_content)
        self.assertIn('obj->scaleView(points,scale)', cpp_content)
        self.assertNotIn('unwrap< gtsam::ConstMatrixView >', cpp_content)
        self.assertNotIn('*points', cpp_content)

        m_file = osp.join(self.MATLAB_ACTUAL_DIR, '+gtsam',
                          'MatrixViewFixture.m')
        with open(m_file, 'r', encoding='UTF-8') as f:
            matlab_content = f.read()

        self.assertIn("isa(varargin{1},'double')", matlab_content)

        matlab_header = osp.join(self.TEST_DIR, '..', 'matlab.h')
        with open(matlab_header, 'r', encoding='UTF-8') as f:
            header_content = f.read()

        self.assertIn('unwrapMatrixView', header_content)
        self.assertIn('mxIsSparse(array)', header_content)
        self.assertIn('mwSize rows', header_content)
        self.assertIn('static_cast<unsigned long long>(rows)', header_content)
        self.assertIn('Eigen::Index m', header_content)
        self.assertIn('Stride(m, 1)', header_content)

    def test_fixed_size_eigen_values(self):
        """MatrixN/VectorN aliases are MATLAB double arrays, not handles."""
        file = osp.join(self.INTERFACE_DIR, 'fixed_size_eigen.i')

        wrapper = MatlabWrapper(module_name='fixed_size_eigen',
                                top_module_namespace=['gtsam'],
                                ignore_classes=[''])
        wrapper.wrap([file], path=self.MATLAB_ACTUAL_DIR)

        cpp_file = osp.join(self.MATLAB_ACTUAL_DIR,
                            'fixed_size_eigen_wrapper.cpp')
        with open(cpp_file, 'r', encoding='UTF-8') as f:
            cpp_content = f.read()

        self.assertIn(
            'gtsam::Matrix3 matrix = unwrapFixedSizeEigen< gtsam::Matrix3 >(in[0]);',
            cpp_content)
        self.assertIn(
            'gtsam::Vector10 vector = unwrapFixedSizeEigen< gtsam::Vector10 >(in[1]);',
            cpp_content)
        self.assertIn('out[0] = wrapFixedSizeEigen(obj->matrix(value));',
                      cpp_content)
        self.assertIn(
            'out[0] = wrapFixedSizeEigen(obj->rectangular(value));',
            cpp_content)
        self.assertIn('out[0] = wrapFixedSizeEigen(obj->vector(value));',
                      cpp_content)
        self.assertIn(
            'out[0] = wrapFixedSizeEigen(pairResult.first);', cpp_content)
        self.assertIn(
            'out[1] = wrapFixedSizeEigen(pairResult.second);', cpp_content)
        self.assertIn(
            'return wrapFixedSizeEigen(value);', cpp_content)
        self.assertIn(
            'out[0] = wrapFixedSizeEigen(obj->matrixProperty);', cpp_content)
        self.assertNotIn('wrap_shared_ptr(std::make_shared<gtsam::Matrix3>',
                         cpp_content)
        self.assertNotIn('unwrap_shared_ptr< gtsam::Vector10 >', cpp_content)

        m_file = osp.join(self.MATLAB_ACTUAL_DIR, '+gtsam',
                          'FixedSizeEigenFixture.m')
        with open(m_file, 'r', encoding='UTF-8') as f:
            matlab_content = f.read()

        self.assertNotIn("isa(varargin{1},'gtsam.Matrix3')", matlab_content)
        self.assertNotIn("isa(varargin{1},'gtsam.Vector10')", matlab_content)
        self.assertIn(
            "isa(varargin{1},'double') && size(varargin{1},1)==3 && size(varargin{1},2)==3",
            matlab_content)
        self.assertIn(
            "isa(varargin{2},'double') && size(varargin{2},1)==10 && size(varargin{2},2)==1",
            matlab_content)

        matlab_header = osp.join(self.TEST_DIR, '..', 'matlab.h')
        with open(matlab_header, 'r', encoding='UTF-8') as f:
            header_content = f.read()

        self.assertIn('mxArray* wrapFixedSizeEigen(', header_content)
        self.assertIn('EigenType unwrapFixedSizeEigen(', header_content)
        self.assertIn('RowsAtCompileTime', header_content)

    def test_pybind_lambda_annotation_is_ignored(self):
        """Pybind-only annotations do not alter generated MATLAB files."""
        source = Path(self.INTERFACE_DIR) / 'pybind_lambda_adapters.i'
        annotated = source.read_text(encoding='UTF-8')
        unannotated = re.sub(r'^[ \t]*@pybind_lambda[ \t]*\n',
                             '',
                             annotated,
                             flags=re.MULTILINE)

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            annotated_source = root / 'annotated.i'
            unannotated_source = root / 'unannotated.i'
            annotated_source.write_text(annotated, encoding='UTF-8')
            unannotated_source.write_text(unannotated, encoding='UTF-8')
            annotated_output = root / 'annotated'
            unannotated_output = root / 'unannotated'
            annotated_output.mkdir()
            unannotated_output.mkdir()

            MatlabWrapper(
                module_name='pybind_lambda_adapters',
                top_module_namespace=['adapters'],
                ignore_classes=[''],
            ).wrap([str(annotated_source)], path=str(annotated_output))
            MatlabWrapper(
                module_name='pybind_lambda_adapters',
                top_module_namespace=['adapters'],
                ignore_classes=[''],
            ).wrap([str(unannotated_source)], path=str(unannotated_output))

            annotated_files = {
                path.relative_to(annotated_output): path.read_bytes()
                for path in annotated_output.rglob('*') if path.is_file()
            }
            unannotated_files = {
                path.relative_to(unannotated_output): path.read_bytes()
                for path in unannotated_output.rglob('*') if path.is_file()
            }
            self.assertEqual(annotated_files, unannotated_files)

    def test_eigen_ref_jacobians(self):
        """Test that Eigen::Ref<MatrixXd> args are treated as Jacobian outputs.

        Ref<MatrixXd> arguments should not appear as inputs in the MATLAB
        dispatch check, and should be returned as extra output arguments
        alongside the primary return value in the generated C++ MEX code.
        Covers: primitive inputs, zero inputs, class-type inputs, static methods.
        See https://github.com/borglab/gtsam/issues/2492
        """
        file = osp.join(self.INTERFACE_DIR, 'eigen_ref.i')

        wrapper = MatlabWrapper(module_name='eigen_ref',
                                top_module_namespace=['gtsam'],
                                ignore_classes=[''])

        wrapper.wrap([file], path=self.MATLAB_ACTUAL_DIR)

        cpp_file = osp.join(self.MATLAB_ACTUAL_DIR, 'eigen_ref_wrapper.cpp')
        with open(cpp_file, 'r', encoding='UTF-8') as f:
            cpp_content = f.read()

        m_file = osp.join(self.MATLAB_ACTUAL_DIR, '+gtsam', 'Pose3.m')
        with open(m_file, 'r', encoding='UTF-8') as f:
            matlab_content = f.read()

        # Must never emit the bogus Eigen.RefMatrixXd MATLAB class check.
        self.assertNotIn('Eigen.RefMatrixXd', matlab_content)
        # Must never try to unwrap Ref args from in[].
        self.assertNotIn('unwrap_shared_ptr< Eigen::MatrixXd >', cpp_content)
        self.assertNotIn('unwrap< Eigen::MatrixXd >', cpp_content)

        # Case 1: transformFrom — primitive input (Point3) + 2 Ref args.
        # MATLAB: only 1 varargin (point), nargout == 3.
        self.assertIn(
            "length(varargin) == 1 && isa(varargin{1},'double')"
            " && size(varargin{1},1)==3 && size(varargin{1},2)==1"
            " && nargout == 3",
            matlab_content)
        # C++: allocates both Ref args, passes without dereference, returns out[1]/out[2].
        self.assertIn('Eigen::MatrixXd Hself = Eigen::MatrixXd();', cpp_content)
        self.assertIn('Eigen::MatrixXd Hpoint = Eigen::MatrixXd();', cpp_content)
        self.assertIn('obj->transformFrom(point,Hself,Hpoint)', cpp_content)
        self.assertIn('out[1] = wrap< Eigen::MatrixXd >(Hself);', cpp_content)
        self.assertIn('out[2] = wrap< Eigen::MatrixXd >(Hpoint);', cpp_content)
        self.assertIn('checkArguments("transformFrom",nargout,nargin-1,1);', cpp_content)

        # Case 2: inverse — zero real inputs + 1 Ref arg.
        # MATLAB: length(varargin) == 0, nargout == 2.
        self.assertIn('length(varargin) == 0 && nargout == 2', matlab_content)
        # C++: single Ref arg allocated and returned via out[1].
        self.assertIn('Eigen::MatrixXd H = Eigen::MatrixXd();', cpp_content)
        self.assertIn('obj->inverse(H)', cpp_content)
        self.assertIn('out[1] = wrap< Eigen::MatrixXd >(H);', cpp_content)
        self.assertIn('checkArguments("inverse",nargout,nargin-1,0);', cpp_content)

        # Case 3: between — class-type input (Pose3) + 2 Ref args.
        # MATLAB: 1 varargin (pose object), nargout == 3.
        self.assertIn(
            "length(varargin) == 1 && isa(varargin{1},'gtsam.Pose3') && nargout == 3",
            matlab_content)
        # C++: pose unwrapped correctly, H1/H2 allocated and returned.
        self.assertIn('Eigen::MatrixXd H1 = Eigen::MatrixXd();', cpp_content)
        self.assertIn('Eigen::MatrixXd H2 = Eigen::MatrixXd();', cpp_content)
        self.assertIn('obj->between(pose,H1,H2)', cpp_content)
        self.assertIn('out[1] = wrap< Eigen::MatrixXd >(H1);', cpp_content)
        self.assertIn('out[2] = wrap< Eigen::MatrixXd >(H2);', cpp_content)

        # Case 4: Expmap — static method + 1 Ref arg.
        # MATLAB: 1 varargin (xi), nargout == 2.
        self.assertIn(
            "length(varargin) == 1 && isa(varargin{1},'double')"
            " && size(varargin{1},2)==1 && nargout == 2",
            matlab_content)
        # C++: Hxi allocated and returned via out[1], nargin not decremented (static).
        self.assertIn('Eigen::MatrixXd Hxi = Eigen::MatrixXd();', cpp_content)
        self.assertIn('gtsam::Pose3::Expmap(xi,Hxi)', cpp_content)
        self.assertIn('out[1] = wrap< Eigen::MatrixXd >(Hxi);', cpp_content)
        self.assertIn('checkArguments("gtsam::Pose3.Expmap",nargout,nargin,1);', cpp_content)

    def test_std_optional(self):
        """Test MATLAB [] <-> std::nullopt and engaged value conversion."""
        file = osp.join(self.INTERFACE_DIR, 'optionals.i')

        wrapper = MatlabWrapper(module_name='optionals',
                                top_module_namespace=['gtsam'],
                                ignore_classes=[''])
        wrapper.wrap([file], path=self.MATLAB_ACTUAL_DIR)

        cpp_file = osp.join(self.MATLAB_ACTUAL_DIR,
                            'optionals_wrapper.cpp')
        with open(cpp_file, 'r', encoding='UTF-8') as f:
            cpp_content = f.read()

        m_file = osp.join(self.MATLAB_ACTUAL_DIR, '+gtsam', 'Pose3.m')
        with open(m_file, 'r', encoding='UTF-8') as f:
            matlab_content = f.read()

        # Empty arrays select nullopt; engaged values retain normal type checks.
        self.assertIn(
            "(isempty(varargin{1}) || isa(varargin{1},'double'))",
            matlab_content)
        self.assertIn(
            "(isempty(varargin{1}) || isa(varargin{1},'gtsam.Pose3'))",
            matlab_content)
        self.assertIn(
            "(isempty(varargin{1}) || isa(varargin{1},'double')"
            " && size(varargin{1},2)==1)", matlab_content)
        self.assertNotIn("isa(varargin{1},'std.optional", matlab_content)

        # Primitive and class-value optionals recurse through the contained
        # type's established wrapping policy.
        self.assertIn(
            'wrap_optional(maybeDouble(available), '
            '[](const double& value) { return wrap< double >(value); })',
            cpp_content)
        self.assertIn(
            'wrap_optional(gtsam::Pose3::MaybePose(available), '
            '[](const gtsam::Pose3& value) { return '
            'wrap_shared_ptr(std::make_shared<gtsam::Pose3>(value), '
            '"gtsam.Pose3", false); })', cpp_content)
        # Arguments and properties use values, not fake optional proxy classes.
        self.assertIn(
            'std::optional<double> value = unwrap_optional<double>(in[1], '
            '[](const mxArray* value) { return unwrap< double >(value); });',
            cpp_content)
        self.assertIn(
            'std::optional<gtsam::Pose3> value = '
            'unwrap_optional<gtsam::Pose3>(in[1], '
            '[](const mxArray* value) { return '
            '*unwrap_shared_ptr< gtsam::Pose3 >'
            '(value, "ptr_gtsamPose3"); });', cpp_content)
        self.assertIn('obj->threshold = threshold;', cpp_content)
        self.assertNotIn('obj->threshold = *threshold;', cpp_content)

        # A pair keeps the wrapper's conventional two-output MATLAB API; an
        # empty optional produces [] for both outputs.
        self.assertIn(
            '[ varargout{1} varargout{2} ] = optionals_wrapper(',
            matlab_content)
        self.assertIn('auto optionalPairResult = '
                      'obj->maybeGaussian(available);', cpp_content)
        self.assertIn('const auto& pairResult = *optionalPairResult;',
                      cpp_content)
        self.assertIn('out[0] = wrap< Vector >(pairResult.first);',
                      cpp_content)
        self.assertIn('out[1] = wrap< Matrix >(pairResult.second);',
                      cpp_content)
        self.assertGreaterEqual(
            cpp_content.count('mxCreateDoubleMatrix(0, 0, mxREAL)'), 2)

        self.assertNotIn('make_shared<std::optional', cpp_content)
        self.assertNotIn('unwrap_shared_ptr< std::optional', cpp_content)

        matlab_header = osp.join(self.TEST_DIR, '..', 'matlab.h')
        with open(matlab_header, 'r', encoding='UTF-8') as f:
            header_content = f.read()
        self.assertIn('mxArray* wrap_optional(', header_content)
        self.assertIn('std::optional<Class> unwrap_optional(',
                      header_content)
        self.assertIn('if (mxIsEmpty(array)) return std::nullopt;',
                      header_content)
        
    def test_functions(self):
        """Test interface file with function info."""
        file = osp.join(self.INTERFACE_DIR, 'functions.i')

        wrapper = MatlabWrapper(
            module_name='functions',
            top_module_namespace=['gtsam'],
            ignore_classes=[''],
        )

        wrapper.wrap([file], path=self.MATLAB_ACTUAL_DIR)

        files = [
            'functions_wrapper.cpp',
            'aGlobalFunction.m',
            'load2D.m',
            'MultiTemplatedFunctionDoubleSize_tDouble.m',
            'MultiTemplatedFunctionStringSize_tDouble.m',
            'overloadedGlobalFunction.m',
            'TemplatedFunctionRot3.m',
            'DefaultFuncInt.m',
            'DefaultFuncObj.m',
            'DefaultFuncString.m',
            'DefaultFuncVector.m',
            'DefaultFuncZero.m',
            'setPose.m',
            'EliminateDiscrete.m',
            'triangulatePoint3Cal3_S2.m',
            'FindKarcherMeanPoint3.m',
            'FindKarcherMeanSO3.m',
            'FindKarcherMeanSO4.m',
            'FindKarcherMeanPose3.m',
        ]

        for file in files:
            actual = osp.join(self.MATLAB_ACTUAL_DIR, file)
            self.compare_and_diff(file, actual)

    def test_class(self):
        """Test interface file with only class info."""
        file = osp.join(self.INTERFACE_DIR, 'class.i')

        wrapper = MatlabWrapper(
            module_name='class',
            top_module_namespace=['gtsam'],
            ignore_classes=[''],
        )

        wrapper.wrap([file], path=self.MATLAB_ACTUAL_DIR)

        files = [
            'class_wrapper.cpp',
            'ForwardKinematics.m',
            'FunDouble.m',
            'FunRange.m',
            'HessianFactor.m',
            'MultipleTemplatesIntDouble.m',
            'MultipleTemplatesIntFloat.m',
            'MyFactorPosePoint2.m',
            'MyVector3.m',
            'MyVector12.m',
            'PrimitiveRefDouble.m',
            'SmartProjectionRigFactorPinholeCameraCal3_S2.m',
            'Test.m',
        ]

        for file in files:
            actual = osp.join(self.MATLAB_ACTUAL_DIR, file)
            self.compare_and_diff(file, actual)

    def test_deconstructors_are_idempotent(self):
        """Repeated MATLAB destruction only deletes collector-owned handles."""
        file = osp.join(self.INTERFACE_DIR, 'class.i')
        wrapper = MatlabWrapper(
            module_name='class',
            top_module_namespace=['gtsam'],
            ignore_classes=[''],
        )
        wrapper.wrap([file], path=self.MATLAB_ACTUAL_DIR)

        cpp_file = osp.join(self.MATLAB_ACTUAL_DIR, 'class_wrapper.cpp')
        with open(cpp_file, 'r', encoding='UTF-8') as generated_file:
            cpp_content = generated_file.read()

        self.assertIn(
            'if(item == collector_Test.end()) {\n'
            '    return;\n'
            '  }\n'
            '  collector_Test.erase(item);\n'
            '  delete self;\n', cpp_content)

    def test_mex_error_path_restores_stream(self):
        """MEX failures restore std::cout before leaving the gateway."""
        file = osp.join(self.INTERFACE_DIR, 'functions.i')
        wrapper = MatlabWrapper(
            module_name='functions',
            top_module_namespace=['gtsam'],
            ignore_classes=[''],
        )
        wrapper.wrap([file], path=self.MATLAB_ACTUAL_DIR)

        cpp_file = osp.join(self.MATLAB_ACTUAL_DIR,
                            'functions_wrapper.cpp')
        with open(cpp_file, 'r', encoding='UTF-8') as generated_file:
            cpp_content = generated_file.read()

        self.assertIn(
            '} catch(const std::exception& e) {\n'
            '    gtwrap::MexErrMsgTxt(', cpp_content)

        matlab_header = osp.join(self.TEST_DIR, '..', 'matlab.h')
        with open(matlab_header, 'r', encoding='UTF-8') as header_file:
            header_content = header_file.read()

        self.assertIn('#include <mex.h>', header_content)
        self.assertNotIn('extern "C" {\n#include <mex.h>\n}',
                         header_content)

    def test_size_t_round_trip(self):
        """Generated size_t wrappers use alias-safe scalar conversions."""
        file = osp.join(self.INTERFACE_DIR, 'matlab_integer_aliases.i')

        wrapper = MatlabWrapper(
            module_name='matlab_integer_aliases',
            top_module_namespace=['gtsam'],
            ignore_classes=[''],
        )
        wrapper.wrap([file], path=self.MATLAB_ACTUAL_DIR)

        cpp_file = osp.join(self.MATLAB_ACTUAL_DIR,
                            'matlab_integer_aliases_wrapper.cpp')
        with open(cpp_file, 'r', encoding='UTF-8') as generated_file:
            cpp_content = generated_file.read()

        self.assertIn('size_t value = unwrap< size_t >(in[0]);', cpp_content)
        self.assertIn(
            'out[0] = wrap< size_t >(roundTripSizeT(value));',
            cpp_content)
        self.assertIn('uint64_t value = unwrap< uint64_t >(in[0]);',
                      cpp_content)
        self.assertIn(
            'out[0] = wrap< uint64_t >(roundTripUint64(value));',
            cpp_content)
        self.assertNotIn('unwrap_shared_ptr< uint64_t >', cpp_content)
        self.assertNotIn('wrap_shared_ptr(std::make_shared<uint64_t>',
                         cpp_content)

        uint64_file = osp.join(self.MATLAB_ACTUAL_DIR, 'roundTripUint64.m')
        with open(uint64_file, 'r', encoding='UTF-8') as generated_file:
            uint64_content = generated_file.read()
        self.assertIn("isa(varargin{1},'uint64')", uint64_content)

        matlab_header = osp.join(self.TEST_DIR, '..', 'matlab.h')
        with open(matlab_header, 'r', encoding='UTF-8') as header_file:
            header_content = header_file.read()

        self.assertIn('if constexpr (std::is_integral<Class>::value)',
                      header_content)
        self.assertIn('if constexpr (std::is_integral<T>::value)',
                      header_content)
        self.assertNotIn('wrap<size_t>(', header_content)
        self.assertNotIn('wrap<uint64_t>(', header_content)
        self.assertIn('attempted wrap of invalid type', header_content)
        self.assertIn('attempted unwrap of invalid type', header_content)

    def test_std_shared_ptr(self):
        """std::shared_ptr<T> generates the same wrapper as T*."""
        interface = """
            namespace ns {{
            class Model {{
              Model();
            }};
            class Factor {{
              Factor({argument} model);
              {model} model() const;
              static {model} Create();
              pair<{model}, {model}> models() const;
              template<T = {{double}}>
              pair<{model}, T> modelAndValue() const;
              {model} property;
            }};
            {model} makeModel({argument} model);
            }}
        """
        generated = []
        for model, argument in (
            ('ns::Model*', 'const ns::Model*'),
            ('std::shared_ptr<ns::Model>', 'const std::shared_ptr<ns::Model>&')):
            with tempfile.TemporaryDirectory() as directory:
                source = Path(directory) / 'pointers.i'
                source.write_text(interface.format(model=model,
                                                   argument=argument),
                                  encoding='UTF-8')
                wrapper = MatlabWrapper(module_name='pointers')
                generated.append(wrapper.wrap([str(source)], path=directory))

        self.assertEqual(generated[0], generated[1])
        self.assertIn('wrap_shared_ptr(obj->model(),"ns.Model", false)',
                      str(generated[1]))

    def test_enum(self):
        """Test interface file with only enum info."""
        file = osp.join(self.INTERFACE_DIR, 'enum.i')

        wrapper = MatlabWrapper(
            module_name='enum',
            top_module_namespace=['gtsam'],
            ignore_classes=[''],
        )

        wrapper.wrap([file], path=self.MATLAB_ACTUAL_DIR)

        files = [
            'enum_wrapper.cpp',
            'Color.m',
            'Pet.m',
            '+Pet/Kind.m',
            '+gtsam/VerbosityLM.m',
            '+gtsam/+MCU/Avengers.m',
            '+gtsam/+MCU/GotG.m',
            '+gtsam/+OptimizerGaussNewtonParams/Verbosity.m',
        ]

        for file in files:
            actual = osp.join(self.MATLAB_ACTUAL_DIR, file)
            self.compare_and_diff(file, actual)

    def test_class_enum_namespace_paths(self):
        """Class enums retain each namespace component, including typedefs."""
        for namespaces in ([], ['outer'], ['outer', 'inner'],
                           ['outer', 'inner', 'detail']):
            with self.subTest(namespaces=namespaces), \
                    tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                source = root / 'class_enums.i'
                qualified = '::'.join(namespaces + ['Base'])
                template = '::'.join(namespaces + ['Loss'])
                source.write_text(
                    ''.join(f'namespace {name} {{\n' for name in namespaces)
                    + f'''
class Base {{
  enum ReweightScheme {{ Scalar, Block }};
  Base(const {qualified}::ReweightScheme scheme);
  {qualified}::ReweightScheme scheme() const;
}};
template<T>
class Loss {{
  enum Mode {{ First, Second }};
  Loss(const This::Mode mode);
  This::Mode mode() const;
}};
typedef {template}<double> LossDouble;
typedef {template}<double> AnotherLossDouble;
'''
                    + '}\n' * len(namespaces), encoding='UTF-8')
                output = root / 'output'
                MatlabWrapper(module_name='class_enums').wrap(
                    [str(source)], path=str(output))

                package = output.joinpath(*(f'+{ns}' for ns in namespaces))
                scheme = package / '+Base' / 'ReweightScheme.m'
                self.assertTrue(scheme.is_file(), str(scheme))
                self.assertIn('Scalar(0)', scheme.read_text(encoding='UTF-8'))
                self.assertTrue((package / '+LossDouble' / 'Mode.m').is_file())
                matlab = (package / 'Base.m').read_text(encoding='UTF-8')
                qualified_enum = '.'.join(namespaces + ['Base', 'ReweightScheme'])
                self.assertIn(f"isa(varargin{{1}},'{qualified_enum}')", matlab)
                cpp = (output / 'class_enums_wrapper.cpp').read_text(
                    encoding='UTF-8')
                self.assertIn(f'"{qualified_enum}"', cpp)
                for alias in ('LossDouble', 'AnotherLossDouble'):
                    alias_enum = '.'.join(namespaces + [alias, 'Mode'])
                    self.assertIn(f'wrap_enum(obj->mode(),"{alias_enum}")', cpp)
                    matlab = (package / f'{alias}.m').read_text(encoding='UTF-8')
                    self.assertIn(f"isa(varargin{{1}},'{alias_enum}')", matlab)

    def test_interface_file_boundaries(self):
        """A trailing line comment cannot consume the next interface file."""
        for ending in ('', '\n', '\r\n'):
            with self.subTest(ending=repr(ending)), \
                    tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                first = root / 'first.i'
                second = root / 'second.i'
                first.write_text(
                    'namespace first { class First { First(); }; }'
                    '// namespace first' + ending, encoding='UTF-8')
                second.write_text(
                    'namespace second { class Second { Second(); }; }',
                    encoding='UTF-8')
                output = root / 'output'
                MatlabWrapper(module_name='boundaries').wrap(
                    [str(first), str(second)], path=str(output))

                self.assertTrue((output / '+first' / 'First.m').is_file())
                self.assertTrue((output / '+second' / 'Second.m').is_file())
                cpp = (output / 'boundaries_wrapper.cpp').read_text(
                    encoding='UTF-8')
                self.assertIn('new first::First()', cpp)
                self.assertIn('new second::Second()', cpp)

    def test_files_of_deleted_classes_are_removed(self):
        """A second run removes the files that call functions of the old MEX file."""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            interface = root / 'demo.i'
            output = root / 'output'
            handwritten = output / '+demo' / 'Handwritten.m'

            # Wrap two classes and a function, and add a file by hand.
            interface.write_text(
                'class Deleted { Deleted(); }; namespace demo { '
                'class Deleted { Deleted(); }; class Kept { Kept(); }; '
                'void deletedFunction(); }',
                encoding='UTF-8')
            MatlabWrapper(module_name='demo').wrap([str(interface)], path=str(output))
            self.assertTrue((output / 'Deleted.m').is_file())
            self.assertTrue((output / '+demo' / 'Deleted.m').is_file())
            self.assertTrue((output / '+demo' / 'deletedFunction.m').is_file())
            handwritten.write_text('function Handwritten()\nend\n', encoding='UTF-8')

            # Wrap the remaining class into the same folder.
            interface.write_text('namespace demo { class Kept { Kept(); }; }',
                                 encoding='UTF-8')
            MatlabWrapper(module_name='demo').wrap([str(interface)], path=str(output))
            remaining = {path.relative_to(output).as_posix() for path in output.rglob('*.m')}
            self.assertEqual(remaining, {'+demo/Handwritten.m', '+demo/Kept.m'})

    def test_enum_arguments_from_other_classes(self):
        """Qualified enums use value conversions regardless of their owner."""
        source = Path(self.INTERFACE_DIR) / 'matlab_enum_arguments.i'
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)
            MatlabWrapper(module_name='matlab_enum_arguments').wrap(
                [str(source)], path=directory)
            cpp = (output / 'matlab_enum_arguments_wrapper.cpp').read_text(
                encoding='UTF-8')
            enum = 'demo::nested::Owner::Mode'
            matlab_enum = 'demo.nested.Owner.Mode'
            self.assertIn(f'{enum} mode = unwrap_enum<{enum}>(in[0]);', cpp)
            self.assertIn(f'{enum} mode = unwrap_enum<{enum}>(in[1]);', cpp)
            self.assertIn('new demo::nested::Consumer(mode)', cpp)
            self.assertIn('demo::nested::Consumer::Echo(mode)', cpp)
            self.assertIn('demo::nested::NoLocalEnum::Echo(mode)', cpp)
            self.assertIn(f'wrap_enum(obj->get(),"{matlab_enum}")', cpp)
            self.assertIn(f'wrap_enum(obj->mode,"{matlab_enum}")', cpp)
            self.assertIn('obj->mode = mode;', cpp)
            self.assertIn(f'unwrap_enum<{enum}>(value)', cpp)
            self.assertIn(f'wrap_enum(value,"{matlab_enum}")', cpp)
            self.assertIn(f'wrap_enum(demo::nested::echo(mode),"{matlab_enum}")', cpp)
            self.assertIn(f'wrap_enum(pairResult.first,"{matlab_enum}")', cpp)
            self.assertIn(f'wrap_enum(pairResult.second,"{matlab_enum}")', cpp)
            self.assertNotIn(f'unwrap_shared_ptr< {enum} >', cpp)
            self.assertNotIn(f'make_shared<{enum}>', cpp)
            self.assertTrue((output / '+demo' / '+nested' / '+Owner' / 'Mode.m').is_file())

    def test_templates(self):
        """Test interface file with template info."""
        file = osp.join(self.INTERFACE_DIR, 'templates.i')

        wrapper = MatlabWrapper(
            module_name='template',
            top_module_namespace=['gtsam'],
            ignore_classes=[''],
        )

        wrapper.wrap([file], path=self.MATLAB_ACTUAL_DIR)

        files = [
            'template_wrapper.cpp', 'ScopedTemplateResult.m',
            'TemplatedConstructor.m'
        ]

        for file in files:
            actual = osp.join(self.MATLAB_ACTUAL_DIR, file)
            self.compare_and_diff(file, actual)

    def test_inheritance(self):
        """Test interface file with class inheritance definitions."""
        file = osp.join(self.INTERFACE_DIR, 'inheritance.i')

        wrapper = MatlabWrapper(
            module_name='inheritance',
            top_module_namespace=['gtsam'],
            ignore_classes=[''],
        )
        wrapper.wrap([file], path=self.MATLAB_ACTUAL_DIR)

        files = [
            'inheritance_wrapper.cpp',
            'MyBase.m',
            'MyTemplateA.m',
            'MyTemplateMatrix.m',
            'MyTemplatePoint2.m',
            'ForwardKinematicsFactor.m',
            'ParentHasTemplateDouble.m',
            'Base.m',
            'Derived.m',
        ]

        for file in files:
            actual = osp.join(self.MATLAB_ACTUAL_DIR, file)
            self.compare_and_diff(file, actual)

    def test_namespaces(self):
        """
        Test interface file with full namespace definition.
        """
        file = osp.join(self.INTERFACE_DIR, 'namespaces.i')

        wrapper = MatlabWrapper(
            module_name='namespaces',
            top_module_namespace=['gtsam'],
            ignore_classes=[''],
        )

        wrapper.wrap([file], path=self.MATLAB_ACTUAL_DIR)

        files = [
            'namespaces_wrapper.cpp',
            '+ns1/aGlobalFunction.m',
            '+ns1/ClassA.m',
            '+ns1/ClassB.m',
            '+ns2/+ns3/ClassB.m',
            '+ns2/aGlobalFunction.m',
            '+ns2/ClassA.m',
            '+ns2/ClassC.m',
            '+ns2/overloadedGlobalFunction.m',
            'ClassD.m',
            '+gtsam/Values.m',
        ]

        for file in files:
            actual = osp.join(self.MATLAB_ACTUAL_DIR, file)
            self.compare_and_diff(file, actual)

    def test_special_cases(self):
        """
        Tests for some unique, non-trivial features.
        """
        file = osp.join(self.INTERFACE_DIR, 'special_cases.i')

        wrapper = MatlabWrapper(
            module_name='special_cases',
            top_module_namespace=['gtsam'],
            ignore_classes=[''],
        )
        wrapper.wrap([file], path=self.MATLAB_ACTUAL_DIR)

        files = [
            'special_cases_wrapper.cpp',
            '+gtsam/GeneralSFMFactorCal3Bundler.m',
            '+gtsam/NonlinearFactorGraph.m',
            '+gtsam/PinholeCameraCal3Bundler.m',
            '+gtsam/SfmTrack.m',
        ]

        for file in files:
            actual = osp.join(self.MATLAB_ACTUAL_DIR, file)
            self.compare_and_diff(file, actual)

    def test_multiple_files(self):
        """
        Test for when multiple interface files are specified.
        """
        file1 = osp.join(self.INTERFACE_DIR, 'part1.i')
        file2 = osp.join(self.INTERFACE_DIR, 'part2.i')

        wrapper = MatlabWrapper(
            module_name='multiple_files',
            top_module_namespace=['gtsam'],
            ignore_classes=[''],
        )

        wrapper.wrap([file1, file2], path=self.MATLAB_ACTUAL_DIR)

        files = [
            'multiple_files_wrapper.cpp',
            '+gtsam/Class1.m',
            '+gtsam/Class2.m',
            '+gtsam/ClassA.m',
        ]

        for file in files:
            actual = osp.join(self.MATLAB_ACTUAL_DIR, file)
            self.compare_and_diff(file, actual)

    def test_scalar_string_and_fixed_width_integer_contracts(self):
        """Check MATLAB scalar generation for strings and fixed-width integers."""
        file = osp.join(self.INTERFACE_DIR, 'matlab_scalar_contracts.i')

        wrapper = MatlabWrapper(
            module_name='matlab_scalar_contracts',
            top_module_namespace=['scalar_contracts'],
            ignore_classes=[''],
        )
        wrapper.wrap([file], path=self.MATLAB_ACTUAL_DIR)

        with open(osp.join(self.MATLAB_ACTUAL_DIR,
                           'matlab_scalar_contracts_wrapper.cpp'),
                  encoding="UTF-8") as wrapper_file:
            wrapper_cpp = wrapper_file.read()
        with open(osp.join(self.MATLAB_ACTUAL_DIR, '+scalar_contracts',
                           'ScalarContract.m'),
                  encoding="UTF-8") as class_file:
            class_m = class_file.read()
        with open(osp.join(self.MATLAB_ACTUAL_DIR, '+scalar_contracts',
                           'GlobalUint32.m'),
                  encoding="UTF-8") as global_file:
            global_m = global_file.read()

        self.assertNotIn('unwrap_shared_ptr< string >', wrapper_cpp)
        self.assertNotIn('unwrap_shared_ptr< uint32_t >', wrapper_cpp)
        self.assertNotIn('unwrap_shared_ptr< std::uint32_t >', wrapper_cpp)
        self.assertIn('string value = unwrap< string >(in[1]);', wrapper_cpp)
        self.assertIn('uint32_t value = unwrap< uint32_t >(in[1]);',
                      wrapper_cpp)
        self.assertIn('std::uint32_t value = unwrap< std::uint32_t >(in[1]);',
                      wrapper_cpp)
        self.assertIn('out[0] = wrap< uint32_t >', wrapper_cpp)
        self.assertIn("isa(varargin{1},'uint32')", class_m)
        self.assertIn("isa(varargin{1},'uint32')", global_m)
        self.assertNotIn("'uint32_t'", class_m)
        self.assertNotIn("'std.uint32_t'", class_m)

    def test_matlab_ownership_handles_stale_and_upcast_handles(self):
        """Keep generated MATLAB ownership idempotent for stale and virtual handles."""
        file = osp.join(self.INTERFACE_DIR, 'matlab_ownership.i')

        wrapper = MatlabWrapper(
            module_name='matlab_ownership',
            top_module_namespace=[''],
            ignore_classes=[''],
        )
        wrapper.wrap([file], path=self.MATLAB_ACTUAL_DIR)

        with open(osp.join(self.MATLAB_ACTUAL_DIR,
                           'matlab_ownership_wrapper.cpp'),
                  encoding="UTF-8") as wrapper_file:
            wrapper_cpp = wrapper_file.read()

        self.assertIn(
            "  item = collector_OwnedThing.find(self);\n"
            "  if(item == collector_OwnedThing.end()) {\n"
            "    return;\n"
            "  }\n"
            "  collector_OwnedThing.erase(item);\n"
            "  delete self;\n"
            "  mexUnlock();\n",
            wrapper_cpp)
        self.assertIn(
            "  Shared *self = new Shared(new OwnedThing());\n"
            "  collector_OwnedThing.insert(self);\n"
            "  mexLock();\n"
            "  out[0] = mxCreateNumericMatrix(1, 1, mxUINT32OR64_CLASS, mxREAL);\n",
            wrapper_cpp)
        self.assertIn(
            "void VirtualDerived_upcastFromVoid_", wrapper_cpp)
        self.assertIn(
            "  Shared *self = new Shared(std::static_pointer_cast<VirtualDerived>(*asVoid));\n"
            "  collector_VirtualDerived.insert(self);\n"
            "  mexLock();\n"
            "  *reinterpret_cast<Shared**>(mxGetData(out[0])) = self;\n",
            wrapper_cpp)
        self.assertIn(
            "  Shared *self = new Shared(std::static_pointer_cast<wraptest::NamespacedVirtualDerived>(*asVoid));\n"
            "  collector_wraptestNamespacedVirtualDerived.insert(self);\n"
            "  mexLock();\n"
            "  *reinterpret_cast<Shared**>(mxGetData(out[0])) = self;\n",
            wrapper_cpp)

    def test_matlab_runtime_proxy_construction_failure_cleans_lock(self):
        """Returned shared_ptr proxy construction must release ownership on failure."""
        with open(osp.join(self.TEST_DIR, '..', 'matlab.h'),
                  encoding="UTF-8") as header_file:
            header = header_file.read()

        self.assertIn("constructionError", header)
        self.assertIn("mxArray **constructionError = nullptr", header)
        self.assertIn(
            "mexCallMATLABWithTrap(1, &result, nargin, input, derivedClassName.c_str())",
            header)
        self.assertNotIn(
            "mexCallMATLAB(1,&result, nargin, input, derivedClassName);",
            header)
        self.assertIn("if (constructionError)", header)
        self.assertIn("*constructionError = exception;", header)
        self.assertIn('gtwrap::ReportMatlabException(', header)
        self.assertIn('"wrap: failed constructing MATLAB proxy object"', header)
        self.assertIn("if (exception || !result)", header)
        self.assertIn("gtwrap::ReportMatlabException(\n"
                      "                exception, \"wrap: failed constructing MATLAB proxy object\");",
                      header)

    def test_non_const_string_ref_is_rejected(self):
        """Reject mutable string references instead of generating lossy wrappers."""
        file = osp.join(self.INTERFACE_DIR, 'matlab_invalid_string_ref.i')

        wrapper = MatlabWrapper(
            module_name='matlab_invalid_string_ref',
            top_module_namespace=['scalar_contracts'],
            ignore_classes=[''],
        )

        with self.assertRaisesRegex(ValueError,
                                    'Non-const string references'):
            wrapper.wrap([file], path=self.MATLAB_ACTUAL_DIR)


class TestWrapCpp(unittest.TestCase):
    """Test the MATLAB wrapper generating against the modern C++ MEX API.

    Mirrors the C-API codegen tests one-to-one: each module's generated
    ``*_wrapper.cpp`` is compared against a golden fixture under
    ``expected/matlab_cpp``, and every generated ``.m`` file is asserted
    byte-identical to the C-API expected output (the `.m` contract does not
    depend on the MEX API).
    """

    # (module, [interface files], kwargs, [curated output files]).
    # Mirrors the per-module file lists of the C-API tests exactly: the
    # `*_wrapper.cpp` is checked against expected/matlab_cpp, every `.m`
    # against expected/matlab (the `.m` contract is API-independent).
    MODULES = [
        ('geometry', ['geometry.i'],
         dict(top_module_namespace=['gtsam'], use_boost_serialization=True),
         ['geometry_wrapper.cpp', '+gtsam/Point2.m', '+gtsam/Point3.m']),
        ('functions', ['functions.i'], dict(top_module_namespace=['gtsam']),
         ['functions_wrapper.cpp', 'aGlobalFunction.m', 'load2D.m',
          'MultiTemplatedFunctionDoubleSize_tDouble.m',
          'MultiTemplatedFunctionStringSize_tDouble.m',
          'overloadedGlobalFunction.m', 'TemplatedFunctionRot3.m',
          'DefaultFuncInt.m', 'DefaultFuncObj.m', 'DefaultFuncString.m',
          'DefaultFuncVector.m', 'DefaultFuncZero.m', 'setPose.m',
          'EliminateDiscrete.m', 'triangulatePoint3Cal3_S2.m',
          'FindKarcherMeanPoint3.m', 'FindKarcherMeanSO3.m',
          'FindKarcherMeanSO4.m', 'FindKarcherMeanPose3.m']),
        ('class', ['class.i'], dict(top_module_namespace=['gtsam']),
         ['class_wrapper.cpp', 'ForwardKinematics.m', 'FunDouble.m',
          'FunRange.m', 'HessianFactor.m', 'MultipleTemplatesIntDouble.m',
          'MultipleTemplatesIntFloat.m', 'MyFactorPosePoint2.m', 'MyVector3.m',
          'MyVector12.m', 'PrimitiveRefDouble.m',
          'SmartProjectionRigFactorPinholeCameraCal3_S2.m', 'Test.m']),
        ('enum', ['enum.i'], dict(top_module_namespace=['gtsam']),
         ['enum_wrapper.cpp', 'Color.m', 'Pet.m', '+Pet/Kind.m',
          '+gtsam/VerbosityLM.m', '+gtsam/+MCU/Avengers.m',
          '+gtsam/+MCU/GotG.m',
          '+gtsam/+OptimizerGaussNewtonParams/Verbosity.m']),
        ('template', ['templates.i'], dict(top_module_namespace=['gtsam']),
         ['template_wrapper.cpp', 'ScopedTemplateResult.m',
          'TemplatedConstructor.m']),
        ('inheritance', ['inheritance.i'], dict(top_module_namespace=['gtsam']),
         ['inheritance_wrapper.cpp', 'MyBase.m', 'MyTemplateA.m',
          'MyTemplateMatrix.m', 'MyTemplatePoint2.m',
          'ForwardKinematicsFactor.m', 'ParentHasTemplateDouble.m']),
        ('namespaces', ['namespaces.i'], dict(top_module_namespace=['gtsam']),
         ['namespaces_wrapper.cpp', '+ns1/aGlobalFunction.m', '+ns1/ClassA.m',
          '+ns1/ClassB.m', '+ns2/+ns3/ClassB.m', '+ns2/aGlobalFunction.m',
          '+ns2/ClassA.m', '+ns2/ClassC.m', '+ns2/overloadedGlobalFunction.m',
          'ClassD.m', '+gtsam/Values.m']),
        ('special_cases', ['special_cases.i'],
         dict(top_module_namespace=['gtsam']),
         ['special_cases_wrapper.cpp', '+gtsam/GeneralSFMFactorCal3Bundler.m',
          '+gtsam/NonlinearFactorGraph.m', '+gtsam/PinholeCameraCal3Bundler.m',
          '+gtsam/SfmTrack.m']),
        ('multiple_files', ['part1.i', 'part2.i'],
         dict(top_module_namespace=['gtsam']),
         ['multiple_files_wrapper.cpp', '+gtsam/Class1.m', '+gtsam/Class2.m',
          '+gtsam/ClassA.m']),
    ]

    def setUp(self) -> None:
        super().setUp()
        self.TEST_DIR = osp.dirname(osp.realpath(__file__))
        self.INTERFACE_DIR = osp.join(self.TEST_DIR, "fixtures")
        self.MATLAB_C_DIR = osp.join(self.TEST_DIR, "expected", "matlab")
        self.MATLAB_CPP_DIR = osp.join(self.TEST_DIR, "expected", "matlab_cpp")
        self.ACTUAL_DIR = osp.join(self.TEST_DIR, "actual", "matlab_cpp")
        os.makedirs(self.ACTUAL_DIR, exist_ok=True)

    def _generate(self, module_name, srcs, kwargs):
        out = osp.join(self.ACTUAL_DIR, module_name)
        os.makedirs(out, exist_ok=True)
        wrapper = MatlabWrapperCpp(module_name=module_name,
                                   ignore_classes=[''], **kwargs)
        wrapper.wrap([osp.join(self.INTERFACE_DIR, s) for s in srcs], path=out)
        return out

    def _assert_match(self, actual, expected, label):
        if not filecmp.cmp(actual, expected, shallow=False):
            os.system(f"diff {actual} {expected}")
        self.assertTrue(filecmp.cmp(actual, expected, shallow=False),
                        f"Mismatch for {label}")

    def test_cpp_typed_eigen_matrices_share_the_numeric_contract(self):
        """The C++ MEX target emits the same typed Eigen conversions."""
        out = self._generate('typed_eigen', ['typed_eigen.i'],
                             dict(top_module_namespace=['typed_eigen']))

        cpp_file = osp.join(out, 'typed_eigen_wrapper.cpp')
        with open(cpp_file, 'r', encoding='UTF-8') as f:
            cpp_content = f.read()

        self.assertIn(
            'unwrap_eigen< Eigen::Matrix<uint8_t,Eigen::Dynamic,Eigen::Dynamic> >',
            cpp_content)
        self.assertIn(
            'unwrap_eigen< Eigen::Matrix<std::uint8_t,Eigen::Dynamic,Eigen::Dynamic> >',
            cpp_content)
        self.assertIn(
            'unwrap_eigen< Eigen::Matrix<float,Eigen::Dynamic,Eigen::Dynamic> >',
            cpp_content)
        self.assertIn(
            'unwrap_eigen< Eigen::Matrix<uint64_t,Eigen::Dynamic,1> >',
            cpp_content)
        self.assertIn(
            'unwrap_eigen< Eigen::Matrix<std::int16_t,2,3> >',
            cpp_content)
        self.assertGreaterEqual(cpp_content.count('wrap_eigen('), 3)

        m_file = osp.join(out, '+typed_eigen', 'TypedEigenFixture.m')
        with open(m_file, 'r', encoding='UTF-8') as f:
            matlab_content = f.read()

        self.assertIn("isa(varargin{1},'uint8')", matlab_content)
        self.assertIn("isa(varargin{1},'single')", matlab_content)
        self.assertIn("isa(varargin{1},'uint64')", matlab_content)
        self.assertIn("isa(varargin{1},'int16')", matlab_content)
        self.assertIn('ismatrix(varargin{1})', matlab_content)
        self.assertIn('size(varargin{1},2)==1', matlab_content)
        self.assertIn('size(varargin{1},1)==2', matlab_content)
        self.assertIn('size(varargin{1},2)==3', matlab_content)

    def test_cpp_modules_match_expected(self):
        """Each module's .cpp matches the C++ golden and its .m the C target."""
        for module_name, srcs, kwargs, files in self.MODULES:
            with self.subTest(module=module_name):
                out = self._generate(module_name, srcs, kwargs)
                for rel in files:
                    actual = osp.join(out, rel)
                    if rel.endswith('.cpp'):
                        expected = osp.join(self.MATLAB_CPP_DIR, rel)
                    else:
                        expected = osp.join(self.MATLAB_C_DIR, rel)
                    self._assert_match(actual, expected, f"{module_name}/{rel}")

    def test_cpp_ownership_uses_safe_handles(self):
        """C++ target uses typed handles and no manual lock/atexit/mxArray."""
        out = self._generate('matlab_ownership', ['matlab_ownership.i'],
                             dict(top_module_namespace=['']))
        with open(osp.join(out, 'matlab_ownership_wrapper.cpp'),
                  encoding="UTF-8") as f:
            cpp = f.read()

        # Lifetime is owned by the MexFunction instance, not the C lock API.
        for banned in ('mexLock', 'mexUnlock', 'mexAtExit', 'mxCreateNumericMatrix',
                       'mxGetData', 'reinterpret_cast<Shared**>'):
            self.assertNotIn(banned, cpp)

        # Stale-handle protection is preserved.
        self.assertIn(
            "  item = collector_OwnedThing.find(self);\n"
            "  if(item == collector_OwnedThing.end()) {\n"
            "    return;\n"
            "  }\n"
            "  collector_OwnedThing.erase(item);\n"
            "  delete self;\n", cpp)
        # Typed handle helpers + virtual upcast preserved.
        self.assertIn("Shared *self = new Shared(new OwnedThing());", cpp)
        self.assertIn("out[0] = make_handle<Shared>(self);", cpp)
        self.assertIn("Shared *self = get_handle<Shared>(in[0]);", cpp)
        self.assertIn("void VirtualDerived_upcastFromVoid_", cpp)
        self.assertIn(
            "Shared *self = new Shared(std::static_pointer_cast<VirtualDerived>(*asVoid));",
            cpp)

    def test_cpp_scalar_contracts(self):
        """Scalar-vs-pointer contracts are identical to the C target."""
        out = self._generate('matlab_scalar_contracts',
                             ['matlab_scalar_contracts.i'],
                             dict(top_module_namespace=['scalar_contracts']))
        with open(osp.join(out, 'matlab_scalar_contracts_wrapper.cpp'),
                  encoding="UTF-8") as f:
            cpp = f.read()

        self.assertNotIn('unwrap_shared_ptr< string >', cpp)
        self.assertNotIn('unwrap_shared_ptr< uint32_t >', cpp)
        self.assertIn('string value = unwrap< string >(in[1]);', cpp)
        self.assertIn('uint32_t value = unwrap< uint32_t >(in[1]);', cpp)
        self.assertIn('out[0] = wrap< uint32_t >', cpp)

    def test_cpp_matrix_view_arguments(self):
        """C++ MEX target keeps matrix views out of pointer unwrap paths."""
        out = self._generate('matrix_views', ['matrix_views.i'],
                             dict(top_module_namespace=['gtsam']))
        with open(osp.join(out, 'matrix_views_wrapper.cpp'),
                  encoding="UTF-8") as f:
            cpp = f.read()
        with open(osp.join(out, '+gtsam', 'MatrixViewFixture.m'),
                  encoding="UTF-8") as f:
            matlab_content = f.read()
        with open(osp.join(self.TEST_DIR, '..', 'matlab_cpp.h'),
                  encoding="UTF-8") as f:
            header_content = f.read()

        self.assertIn(
            'gtsam::ConstMatrixView points = unwrapMatrixView< gtsam::ConstMatrixView >(in[1]);',
            cpp)
        self.assertIn('obj->acceptView(points);', cpp)
        self.assertNotIn('unwrap_shared_ptr< gtsam::ConstMatrixView >', cpp)
        self.assertNotIn('unwrap< gtsam::ConstMatrixView >', cpp)
        self.assertIn("isa(varargin{1},'double')", matlab_content)
        self.assertIn('unwrapMatrixView', header_content)
        self.assertIn('SPARSE_DOUBLE', header_content)
        self.assertIn('std::numeric_limits<Eigen::Index>', header_content)
        self.assertIn('Stride(m, 1)', header_content)

    def test_cpp_entry_point_structure(self):
        """The generated file exposes a single MexFunction via matlab_cpp.h."""
        out = self._generate('geometry', ['geometry.i'],
                             dict(top_module_namespace=['gtsam'],
                                  use_boost_serialization=True))
        with open(osp.join(out, 'geometry_wrapper.cpp'), encoding="UTF-8") as f:
            cpp = f.read()
        self.assertEqual(cpp.count('class MexFunction'), 1)
        self.assertIn('#include <wrap/matlab_cpp.h>', cpp)
        self.assertIn('~MexFunction() override {\n    try {', cpp)
        self.assertIn('} catch(...) {', cpp)
        self.assertIn('if(!rttiRegistered_) {', cpp)
        self.assertIn('_geometry_RTTIRegister(ctx.engine);', cpp)
        self.assertIn('rttiRegistered_ = true;', cpp)
        self.assertIn('WrapIn in(inputs, 1);', cpp)
        self.assertIn('bool rttiRegistered_ = false;', cpp)
        self.assertNotIn(
            'std::vector<matlab::data::Array> in(inputs.begin() + 1, inputs.end());',
            cpp)
        # mexAdapter.hpp is pulled in once via matlab_cpp.h, not the wrapper.
        self.assertNotIn('mexAdapter.hpp', cpp)


if __name__ == '__main__':
    unittest.main()
