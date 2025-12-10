public class fntest_simp_02 {
    public static int f1(){return 1;}
    public static int f2(){return 2;}
    
    public static int f3(){
        int a = f1();
        int b = f2();
        return a + b;
    }

    public static void main(String[] args) {
        System.out.println(f3());
    }
}